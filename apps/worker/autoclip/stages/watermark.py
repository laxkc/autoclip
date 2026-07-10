"""Watermark / logo detection — WARN-ONLY (docs/01 hard rule).

We detect static overlays so the user knows their exported clips will
carry them. We never remove, blur, or cover marks — no exceptions.

Method: sample frames evenly across the video; a burned-in mark is the
rare thing that is BOTH temporally frozen (near-zero per-pixel variance
across minutes of footage) AND sharp (edges survive in the mean frame,
where moving content averages to mush). Connected regions of such pixels,
filtered by size and aspect, are reported as normalized boxes.
"""

from __future__ import annotations

import numpy as np

from ..library import VideoLibrary

N_FRAMES = 12
STD_MAX = 6.0        # per-pixel temporal std below this = frozen
AREA_MIN = 0.0002    # ignore specks (<0.02% of frame)
AREA_MAX = 0.05      # ignore huge regions (static scenes, title cards)
SPAN_MAX = 0.6       # ignore full-width lines (letterbox edges, bars)


def _sample_gray(lib: VideoLibrary) -> "np.ndarray | None":
    import cv2  # deferred: heavy import

    cap = cv2.VideoCapture(str(lib.source))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    if total < N_FRAMES * 2:
        cap.release()
        return None
    idxs = np.linspace(total * 0.05, total * 0.95, N_FRAMES).astype(int)
    frames = []
    for i in idxs:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
        ok, frame = cap.read()
        if not ok:
            continue
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        frames.append(cv2.resize(gray, (480, 270)))
    cap.release()
    return np.stack(frames).astype(np.float32) if len(frames) >= 6 else None


def detect(lib: VideoLibrary) -> dict:
    import cv2

    stack = _sample_gray(lib)
    if stack is None:
        return {"detected": False, "regions": [], "frames_sampled": 0}

    std = stack.std(axis=0)
    mean = stack.mean(axis=0).astype(np.uint8)
    edges = cv2.Canny(mean, 60, 140)
    mask = ((std < STD_MAX) & (edges > 0)).astype(np.uint8)
    # bridge letter gaps so a wordmark becomes one region
    mask = cv2.dilate(mask, np.ones((7, 7), np.uint8))

    h, w = mask.shape
    n, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    regions = []
    for i in range(1, n):
        x, y, bw, bh, area = stats[i]
        frac = (bw * bh) / (w * h)
        if not (AREA_MIN <= frac <= AREA_MAX):
            continue
        if bw / w > SPAN_MAX or bh / h > SPAN_MAX:
            continue
        box_std = std[y:y + bh, x:x + bw]
        confidence = round(float((box_std < STD_MAX).mean()), 2)
        if confidence < 0.5:
            continue
        regions.append({
            "x": round(float(x) / w, 3), "y": round(float(y) / h, 3),
            "w": round(float(bw) / w, 3), "h": round(float(bh) / h, 3),
            "confidence": confidence,
        })
    regions.sort(key=lambda r: -r["confidence"])
    return {"detected": bool(regions), "regions": regions[:8],
            "frames_sampled": int(stack.shape[0])}


def run(lib: VideoLibrary, force: bool = False) -> dict:
    """Idempotent stage wrapper — writes watermark.json next to the
    other artifacts."""
    import json

    out = lib.root / "watermark.json"
    if out.exists() and not force:
        return json.loads(out.read_text())
    result = detect(lib)
    out.write_text(json.dumps(result, indent=2))
    return result
