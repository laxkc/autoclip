"""Pipeline orchestration shared by the CLI and the worker process.

run_analysis() executes stages 1-7 (ingest -> Claude scoring) with an
optional progress callback. Rendering stays separate — it happens per clip
on approval (worker render jobs) or in bulk from the CLI.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from . import config, sam3
from .library import VideoLibrary, make_video_id
from .llm import adapter
from .schemas import (Candidate, CandidateList, ClipVerdict, Transcript,
                      VideoMeta, VideoProfile)
from .stages import audio, candidates, ingest, scenes, signals, transcribe

# cumulative progress estimate after each stage (transcription dominates)
STAGE_PCT = {
    "ingest": 5, "audio": 12, "transcribe": 62, "scenes": 77,
    "signals": 85, "profile": 89, "candidates": 90, "scoring": 100,
}

ProgressFn = Callable[[str, int], None]


@dataclass
class AnalysisResult:
    lib: VideoLibrary
    meta: VideoMeta
    transcript: Transcript
    candidates: CandidateList
    verdicts: list[ClipVerdict]
    llm_fallback: bool
    profile: "VideoProfile | None" = None


def _assign_quotas(profile: VideoProfile, duration: float) -> None:
    """Yield planning (docs/09): ~2 clips per 5 min, split across lines,
    min LINE_MIN_CLIPS each. Deterministic code, not an LLM guess."""
    if not profile.categories:
        return
    total = int(round(duration / config.YIELD_SEC_PER_CLIP))
    total = max(config.YIELD_MIN_TOTAL, min(config.YIELD_MAX_TOTAL, total))
    per = max(config.LINE_MIN_CLIPS,
              int(round(total / len(profile.categories))))
    for c in profile.categories:
        c.quota = per


def _full_transcript_text(transcript: Transcript, max_chars: int = 30000) -> str:
    """Whole timestamped transcript for mining (docs/09); if it exceeds the
    cap, thin evenly rather than truncating the tail."""
    segs = transcript.segments
    if not segs:
        return ""
    lines = [f"[{int(s.start) // 60}:{int(s.start) % 60:02d}] {s.text}"
             for s in segs]
    text = "\n".join(lines)
    step = 1
    while len(text) > max_chars and step < 8:
        step += 1
        text = "\n".join(lines[::step])
    return text


def _transcript_sample(transcript: Transcript, max_chars: int = 3000) -> str:
    """Evenly spaced excerpts across the whole video, timestamped."""
    segs = transcript.segments
    if not segs:
        return ""
    step = max(1, len(segs) // 30)
    parts = []
    total = 0
    for seg in segs[::step]:
        line = f"[{int(seg.start) // 60}:{int(seg.start) % 60:02d}] {seg.text}"
        total += len(line)
        if total > max_chars:
            break
        parts.append(line)
    return "\n".join(parts)


def _signal_stats(signals, scenes_count: int) -> str:
    import numpy as np

    cols = signals.columns

    def mean(name: str) -> float:
        col = cols.get(name)
        return float(np.mean(col)) if col else 0.0

    speech = 1.0 - mean("silence")
    subj = float(np.mean([1 if v > 0 else 0 for v in
                          cols.get("subject_presence", [0])]))
    return (f"speech in {speech:.0%} of seconds, "
            f"avg motion {mean('motion'):.2f}, "
            f"audio spikes {mean('audio_spike'):.2f}, "
            f"{scenes_count} scene cuts, "
            f"animals/people visible in {subj:.0%} of sampled frames")


def _profile_preset(profile: "VideoProfile") -> config.Preset:
    """Candidate-generation weights from the profile's signal emphasis,
    blended with the balanced auto weights as a floor (docs/08)."""
    base = dict(config.PRESETS["auto"].weights)
    emphasis = profile.signal_emphasis or {}
    weights = {}
    for name, w in base.items():
        if name == "silence":
            weights[name] = w  # silence stays a penalty
            continue
        e = emphasis.get(name)
        weights[name] = round(0.5 * w + 0.5 * max(0.0, min(1.0, e)) * 0.4, 3) \
            if e is not None else w
    return config.Preset("auto", weights, pool=config.PRESETS["auto"].pool,
                         top_n=config.PRESETS["auto"].top_n)


def select_clips(verdicts: list[ClipVerdict], preset_name: str,
                 profile: "VideoProfile | None" = None) -> list[ClipVerdict]:
    """Which verdicts become clips. Presets: plain top-N. Auto mode: fill
    each content line up to its quota (docs/09)."""
    preset = config.PRESETS[preset_name]
    ranked = sorted(verdicts, key=lambda v: -v.score)
    if preset_name != "auto":
        return ranked[:preset.top_n]
    quotas = ({c.slug: (c.quota or config.AUTO_TOP_PER_CATEGORY)
               for c in profile.categories} if profile else {})
    per_category: dict[str, int] = {}
    picked = []
    for v in ranked:
        if v.score < config.AUTO_MIN_SCORE:
            continue
        cap = quotas.get(v.clip_type, config.AUTO_TOP_PER_CATEGORY)
        n = per_category.get(v.clip_type, 0)
        if n >= cap:
            continue
        per_category[v.clip_type] = n + 1
        picked.append(v)
    return picked


def apply_trim(c: Candidate, v: ClipVerdict, duration: float) -> tuple[float, float]:
    start = max(0.0, c.start + v.suggested_trim.start_offset)
    end = min(duration, c.end + v.suggested_trim.end_offset)
    if end - start < config.MIN_CLIP_SEC or end - start > config.MAX_CLIP_SEC:
        start, end = c.start, c.end  # trim broke the bounds: keep original
    return start, end


def run_analysis(source: Path, preset_name: str, rights: str,
                 title: Optional[str] = None, video_id: Optional[str] = None,
                 fast: bool = False, no_llm: bool = False, force: bool = False,
                 focus_hint: str = "",
                 progress: Optional[ProgressFn] = None) -> AnalysisResult:
    # report the stage that is STARTING (at the previous stage's cumulative
    # pct) so long stages — transcription above all — read as in-progress,
    # not as the last finished stage sitting frozen.
    def report(stage: str, pct: int) -> None:
        if progress:
            progress(stage, pct)

    preset = config.PRESETS[preset_name]
    lib = VideoLibrary(video_id or make_video_id(source))

    report("ingest", 0)
    meta = ingest.run(lib, source, title=title or source.stem,
                      rights_status=rights, force=force)  # type: ignore[arg-type]

    report("audio", STAGE_PCT["ingest"])
    audio.run(lib, force=force)

    report("transcribe", STAGE_PCT["audio"])
    span = STAGE_PCT["transcribe"] - STAGE_PCT["audio"]
    transcript = transcribe.run(
        lib, fast=fast, force=force,
        progress=lambda frac: report(
            "transcribe", STAGE_PCT["audio"] + int(frac * span)),
    )

    report("scenes", STAGE_PCT["transcribe"])
    scene_list = scenes.run(lib, force=force)

    report("signals", STAGE_PCT["scenes"])
    sig = signals.run(lib, meta, transcript, scene_list, force=force)

    # warn-only watermark detection (docs/07 Phase 11) — cheap, cached
    from .stages import watermark as watermark_stage
    watermark_stage.run(lib, force=force)

    # pass 1 (docs/08): understand the video, invent its categories
    profile = None
    nominations = None
    pool_override = 0
    if preset_name == "auto" and not no_llm:
        report("profile", STAGE_PCT["signals"])
        profile = adapter.profile_video(
            lib, meta, _transcript_sample(transcript),
            _signal_stats(sig, len(scene_list.scenes)),
            focus_hint=focus_hint, force=force)
        _assign_quotas(profile, meta.duration)
        lib.write_model(lib.video_profile, profile)
        preset = _profile_preset(profile)

        # per-line semantic mining (docs/09): coverage, not just peaks
        nominations = adapter.mine_moments(
            lib, meta, _full_transcript_text(transcript), profile,
            force=force) or []
        pool_override = 2 * sum(c.quota for c in profile.categories)

        # SAM 3 visual mining (docs/10): when the video is visually driven
        # (little/no speech), concept presence sweeps replace the transcript
        # as the source of nominations
        speech_cov = (sum(s.end - s.start for s in transcript.segments)
                      / max(meta.duration, 1.0))
        if (profile.visual_subjects
                and speech_cov < config.SAM3_SPEECH_COVERAGE_MAX
                and sam3.available()):
            sv_id = sam3.ensure_video(lib, meta)
            if sv_id:
                report("candidates", STAGE_PCT["profile"])
                moments = sam3.find(sv_id, profile.visual_subjects) or {}
                from .schemas import MinedMoment
                for concept, ms in moments.items():
                    for m in ms[:6]:
                        nominations.append(MinedMoment(
                            start=m["start"], end=m["end"],
                            note=f"{concept} visible "
                                 f"(peak conf {m['peak_conf']:.2f})"))

    report("candidates", STAGE_PCT["profile"])
    cand_list = candidates.run(lib, sig, scene_list, transcript,
                               preset, meta.duration,
                               nominations=nominations,
                               pool_override=pool_override, force=force)

    # visual layers for silent/low-speech footage (docs/10):
    # SAM3 tracks say WHERE things move; keyframe descriptions say WHAT
    # is happening — together they replace the missing transcript
    visually_driven = (
        profile is not None and not no_llm
        and (sum(s.end - s.start for s in transcript.segments)
             / max(meta.duration, 1.0)) < config.SAM3_SPEECH_COVERAGE_MAX)
    if visually_driven:
        if profile.visual_subjects and sam3.available():
            sv_id = sam3.ensure_video(lib, meta)
            if sv_id:
                sam3.enrich_candidates(lib, sv_id, cand_list.candidates,
                                       profile.visual_subjects)
        descs = adapter.describe_keyframes(lib, meta, cand_list.candidates)
        for c in cand_list.candidates:
            desc = descs.get(f"{c.start:.1f}-{c.end:.1f}")
            if desc and not c.transcript_excerpt:
                c.transcript_excerpt = f"[what the frame shows] {desc}"
        lib.write_model(lib.candidates, cand_list)

    report("scoring", STAGE_PCT["candidates"])
    fallback = False
    if not cand_list.candidates:
        verdicts: list[ClipVerdict] = []
    elif no_llm:
        verdicts = adapter._signal_only_fallback(cand_list.candidates)
        fallback = True
    else:
        scores = adapter.score_candidates(lib, meta, cand_list.candidates,
                                          preset_name, profile=profile,
                                          force=force)
        verdicts, fallback = scores.verdicts, scores.fallback
    report("scoring", STAGE_PCT["scoring"])

    # backfill labels for verdicts that named a known category slug
    if profile:
        labels = {c.slug: c.label for c in profile.categories}
        for v in verdicts:
            if not v.clip_label:
                v.clip_label = labels.get(v.clip_type, "")

    return AnalysisResult(lib=lib, meta=meta, transcript=transcript,
                          candidates=cand_list, verdicts=verdicts,
                          llm_fallback=fallback, profile=profile)
