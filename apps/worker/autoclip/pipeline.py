"""Pipeline orchestration shared by the CLI and the worker process.

run_analysis() executes stages 1-7 (ingest -> Claude scoring) with an
optional progress callback. Rendering stays separate — it happens per clip
on approval (worker render jobs) or in bulk from the CLI.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from . import config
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


def select_clips(verdicts: list[ClipVerdict], preset_name: str) -> list[ClipVerdict]:
    """Which verdicts become clips. Presets: plain top-N. Auto mode: top N
    per category so every content line gets its own set (docs/06)."""
    preset = config.PRESETS[preset_name]
    ranked = sorted(verdicts, key=lambda v: -v.score)
    if preset_name != "auto":
        return ranked[:preset.top_n]
    per_category: dict[str, int] = {}
    picked = []
    for v in ranked:
        if v.score < config.AUTO_MIN_SCORE:
            continue
        n = per_category.get(v.clip_type, 0)
        if n >= config.AUTO_TOP_PER_CATEGORY:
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

    # pass 1 (docs/08): understand the video, invent its categories
    profile = None
    if preset_name == "auto" and not no_llm:
        report("profile", STAGE_PCT["signals"])
        profile = adapter.profile_video(
            lib, meta, _transcript_sample(transcript),
            _signal_stats(sig, len(scene_list.scenes)),
            focus_hint=focus_hint, force=force)
        preset = _profile_preset(profile)

    report("candidates", STAGE_PCT["profile"])
    cand_list = candidates.run(lib, sig, scene_list, transcript,
                               preset, meta.duration, force=force)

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
