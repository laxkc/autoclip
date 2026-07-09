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
                      VideoMeta)
from .stages import audio, candidates, ingest, scenes, signals, transcribe

# cumulative progress estimate after each stage (transcription dominates)
STAGE_PCT = {
    "ingest": 5, "audio": 12, "transcribe": 62, "scenes": 77,
    "signals": 88, "candidates": 90, "scoring": 100,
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

    report("candidates", STAGE_PCT["signals"])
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
                                          preset_name, force=force)
        verdicts, fallback = scores.verdicts, scores.fallback
    report("scoring", STAGE_PCT["scoring"])

    return AnalysisResult(lib=lib, meta=meta, transcript=transcript,
                          candidates=cand_list, verdicts=verdicts,
                          llm_fallback=fallback)
