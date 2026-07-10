"""Stage 6 — Candidate generation: pure code, no AI (docs/03).

interest curve -> peaks -> expand to scene/sentence boundaries -> merge ->
clamp -> drop boring -> top pool. Each candidate carries the transcript
excerpt and signal summary that Claude will see in stage 7.
"""

from __future__ import annotations

import numpy as np

from .. import config
from ..config import Preset
from ..library import VideoLibrary
from ..schemas import (Candidate, CandidateList, MinedMoment, SceneList,
                       Signals, Transcript)


def _fmt(sec: float) -> str:
    return f"{int(sec) // 60}:{int(sec) % 60:02d}"


def _interest_curve(signals: Signals, preset: Preset) -> np.ndarray:
    n = signals.seconds
    curve = np.zeros(n)
    for name, weight in preset.weights.items():
        col = np.array(signals.columns.get(name, [0.0] * n))
        curve += weight * col
    # 5s moving average keeps peaks from being single-frame noise
    kernel = np.ones(5) / 5
    return np.convolve(curve, kernel, mode="same")


def _find_peaks(curve: np.ndarray) -> list[int]:
    threshold = curve.mean() + 0.5 * curve.std()
    peaks = [t for t in range(1, len(curve) - 1)
             if curve[t] >= threshold
             and curve[t] >= curve[t - 1] and curve[t] >= curve[t + 1]]
    return sorted(peaks, key=lambda t: -curve[t])


def _expand(peak: int, curve: np.ndarray, scenes: SceneList,
            transcript: Transcript, duration: float) -> tuple[float, float, bool]:
    """Grow a window around the peak, snapping to scene then sentence bounds."""
    start, end = float(peak), float(peak + 1)
    aligned = False

    enclosing = [s for s in scenes.scenes if s.start <= peak < s.end]
    if enclosing:
        start, end = enclosing[0].start, enclosing[0].end
        aligned = True
        # absorb neighboring scenes until minimum length
        idx = scenes.scenes.index(enclosing[0])
        lo, hi = idx, idx
        while end - start < config.MIN_CLIP_SEC and (lo > 0 or hi < len(scenes.scenes) - 1):
            grow_left = lo > 0 and (hi >= len(scenes.scenes) - 1 or
                                    curve[int(scenes.scenes[lo - 1].start)] >=
                                    curve[min(int(scenes.scenes[hi + 1].start), len(curve) - 1)])
            if grow_left:
                lo -= 1
                start = scenes.scenes[lo].start
            else:
                hi += 1
                end = scenes.scenes[hi].end

    # snap outward to sentence boundaries when speech exists
    for seg in transcript.segments:
        if seg.start <= start <= seg.end:
            start = seg.start
        if seg.start <= end <= seg.end:
            end = seg.end

    start = max(0.0, start)
    end = min(duration, end)
    if end - start > config.MAX_CLIP_SEC:
        # keep the side containing the peak
        if peak - start > end - peak:
            start = end - config.MAX_CLIP_SEC
        else:
            end = start + config.MAX_CLIP_SEC
    if end - start < config.MIN_CLIP_SEC:
        pad = (config.MIN_CLIP_SEC - (end - start)) / 2
        start = max(0.0, start - pad)
        end = min(duration, start + config.MIN_CLIP_SEC)
    return start, end, aligned


def _excerpt(transcript: Transcript, start: float, end: float) -> str:
    lo = start - config.EXCERPT_CONTEXT_SEC
    hi = end + config.EXCERPT_CONTEXT_SEC
    parts = [s.text for s in transcript.segments if s.end >= lo and s.start <= hi]
    return " ".join(parts)


def _loop_score(lib: VideoLibrary, start: float, end: float) -> float:
    """First/last-frame similarity (0-1). High = the clip can loop —
    the last frame flows back into the first (docs/06 viral rubric)."""
    import cv2

    cap = cv2.VideoCapture(str(lib.source))
    frames = []
    for t in (start + 0.2, max(start, end - 0.4)):
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            cap.release()
            return 0.0
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        frames.append(cv2.resize(gray, (64, 36)).astype(np.float32))
    cap.release()
    return float(1.0 - np.abs(frames[0] - frames[1]).mean() / 255.0)


def _signal_summary(signals: Signals, start: float, end: float) -> str:
    lo, hi = int(start), min(int(np.ceil(end)), signals.seconds)
    events = []
    for name, label in [("motion", "motion spike"), ("audio_spike", "loudness spike"),
                        ("scene_change", "scene change")]:
        col = np.array(signals.columns[name][lo:hi])
        if len(col) and col.max() > 0.6:
            t = lo + int(col.argmax())
            events.append(f"{label} at {_fmt(t)} ({col.max():.2f})")
    sil = np.array(signals.columns["silence"][lo:hi])
    ratio = sil.mean() if len(sil) else 1.0
    events.append(f"silence ratio {int(ratio * 100)}%")
    return ", ".join(events)


def _clamp_window(start: float, end: float, duration: float) -> tuple[float, float]:
    start = max(0.0, start)
    end = min(duration, end)
    if end - start < config.MIN_CLIP_SEC:
        pad = (config.MIN_CLIP_SEC - (end - start)) / 2
        start = max(0.0, start - pad)
        end = min(duration, start + config.MIN_CLIP_SEC)
    if end - start > config.MAX_CLIP_SEC:
        end = start + config.MAX_CLIP_SEC
    return start, end


def run(lib: VideoLibrary, signals: Signals, scenes: SceneList,
        transcript: Transcript, preset: Preset, duration: float,
        nominations: "list[MinedMoment] | None" = None,
        pool_override: int = 0,
        force: bool = False) -> CandidateList:
    if lib.candidates.exists() and not force:
        cached = CandidateList.model_validate(lib.read_json(lib.candidates))
        has_tags = any(c.suggested_category for c in cached.candidates)
        # a pre-mining artifact is stale once nominations exist (docs/09)
        if cached.preset == preset.name and (has_tags or not nominations):
            return cached

    curve = _interest_curve(signals, preset)
    windows: list[tuple[float, float, bool]] = []
    for peak in _find_peaks(curve):
        start, end, aligned = _expand(peak, curve, scenes, transcript, duration)
        # merge with an existing overlapping/near window
        for i, (s, e, a) in enumerate(windows):
            if start <= e + config.MERGE_GAP_SEC and end >= s - config.MERGE_GAP_SEC:
                merged_s, merged_e = min(s, start), max(e, end)
                if merged_e - merged_s <= config.MAX_CLIP_SEC:
                    windows[i] = (merged_s, merged_e, a and aligned)
                break
        else:
            windows.append((start, end, aligned))

    silence = np.array(signals.columns["silence"])
    motion = np.array(signals.columns["motion"])
    scored = []
    for start, end, aligned in windows:
        lo, hi = int(start), min(int(np.ceil(end)), signals.seconds)
        boring = float(((silence[lo:hi] > 0.5)
                        & (motion[lo:hi] < config.BORING_MOTION_MAX)).mean())
        if boring > config.MAX_BORING_RATIO:
            continue
        scored.append((float(curve[lo:hi].mean()), start, end, aligned, ""))

    # merge semantic nominations (docs/09): content-driven windows are never
    # boring-filtered; an overlapping signal window inherits the line tag
    for m in nominations or []:
        n_start, n_end = _clamp_window(m.start, m.end, duration)
        merged = False
        for i, (interest, s, e, aligned, tag) in enumerate(scored):
            overlap = min(e, n_end) - max(s, n_start)
            # merge only when the windows mostly cover EACH OTHER — a short
            # beat inside a long signal window is a distinct moment, not a
            # duplicate (max, not min: min swallowed every nomination that
            # fell inside a big blob)
            if overlap > 0.5 * max(e - s, n_end - n_start):
                if not tag:
                    scored[i] = (interest, s, e, aligned, m.category)
                merged = True
                break
        if not merged:
            lo = int(n_start)
            hi = min(int(np.ceil(n_end)), signals.seconds)
            interest = float(curve[lo:hi].mean()) if hi > lo else 0.0
            scored.append((interest, n_start, n_end, False, m.category))

    scored.sort(key=lambda t: -t[0])
    pool = max(preset.pool, pool_override)
    # tagged (line-nominated) windows always survive the pool cut
    tagged = [t for t in scored if t[4]]
    untagged = [t for t in scored if not t[4]]
    kept = (tagged + untagged)[:max(pool, len(tagged))]

    result = CandidateList(preset=preset.name, candidates=[
        Candidate(
            id=i + 1, start=round(start, 2), end=round(end, 2),
            interest=round(interest, 4),
            transcript_excerpt=_excerpt(transcript, start, end),
            signal_summary=(
                _signal_summary(signals, start, end)
                + f", loop potential {_loop_score(lib, start, end):.2f}"
            ),
            scene_aligned=aligned,
            suggested_category=tag,
        )
        for i, (interest, start, end, aligned, tag) in enumerate(kept)
    ])
    lib.write_model(lib.candidates, result)
    return result
