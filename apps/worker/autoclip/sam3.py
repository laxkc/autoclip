"""Client for the user-hosted SAM 3 tracking service (docs/10).

The service is dumb (raw normalized tracks); everything intelligent —
event derivation, crop paths, scoring — happens here. Every entry point
degrades to a no-op when the service is down: the pipeline never depends
on it.
"""

from __future__ import annotations

import json
import logging
import subprocess
import time
from pathlib import Path
from typing import Optional

import requests

from . import config
from .library import VideoLibrary
from .schemas import VideoMeta

log = logging.getLogger(__name__)

_HEALTH = {"t": 0.0, "ok": False}


def available() -> bool:
    """Health-gated availability, cached 60s (docs/10: probe, degrade)."""
    if not config.SAM3_URL:
        return False
    now = time.monotonic()
    if now - _HEALTH["t"] < 60:
        return _HEALTH["ok"]
    try:
        r = requests.get(f"{config.SAM3_URL}/health", timeout=5)
        ok = r.ok and r.json().get("model_loaded") is True
    except requests.RequestException:
        ok = False
    if not ok:
        log.warning("SAM3 service unavailable at %s", config.SAM3_URL)
    _HEALTH.update(t=now, ok=ok)
    return ok


def _state_path(lib: VideoLibrary) -> Path:
    return lib.root / "sam3.json"


def _load_state(lib: VideoLibrary) -> dict:
    p = _state_path(lib)
    return json.loads(p.read_text()) if p.exists() else {}


def _save_state(lib: VideoLibrary, state: dict) -> None:
    _state_path(lib).write_text(json.dumps(state, indent=2))


def _proxy_720p(lib: VideoLibrary, meta: VideoMeta) -> Path:
    """The service stores 720p anyway — don't ship more pixels than that."""
    if meta.height <= 720:
        return lib.source
    proxy = lib.root / "proxy720.mp4"
    if not proxy.exists():
        ffmpeg_bin, _ = config.ffmpeg_paths()
        subprocess.run(
            [ffmpeg_bin, "-y", "-v", "error", "-i", str(lib.source),
             "-vf", "scale=-2:720", "-c:v", "h264_videotoolbox", "-b:v", "4M",
             "-c:a", "aac", "-b:a", "128k", str(proxy)],
            check=True,
        )
    return proxy


def ensure_video(lib: VideoLibrary, meta: VideoMeta) -> Optional[str]:
    """Upload once per source (service is content-hash idempotent); cache id."""
    state = _load_state(lib)
    if state.get("video_id"):
        return state["video_id"]
    try:
        proxy = _proxy_720p(lib, meta)
        with proxy.open("rb") as f:
            r = requests.post(f"{config.SAM3_URL}/videos",
                              files={"file": (proxy.name, f, "video/mp4")},
                              timeout=600)
        r.raise_for_status()
        video_id = r.json()["video_id"]
        _save_state(lib, {**state, "video_id": video_id})
        return video_id
    except (requests.RequestException, subprocess.CalledProcessError,
            KeyError) as e:
        log.warning("SAM3 upload failed: %s", e)
        return None


def _run_job(path: str, payload: dict) -> Optional[dict]:
    """Submit an async job and poll it to completion (docs/10 job pattern)."""
    try:
        r = requests.post(f"{config.SAM3_URL}{path}", json=payload, timeout=30)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        job_id = r.json()["job_id"]
        deadline = time.monotonic() + config.SAM3_JOB_TIMEOUT_SEC
        while time.monotonic() < deadline:
            j = requests.get(f"{config.SAM3_URL}/jobs/{job_id}", timeout=15)
            j.raise_for_status()
            job = j.json()
            if job["status"] == "done":
                return job
            if job["status"] == "error":
                log.warning("SAM3 job %s failed: %s", job_id, job.get("error"))
                return None
            time.sleep(config.SAM3_POLL_SEC)
        log.warning("SAM3 job %s timed out", job_id)
    except requests.RequestException as e:
        log.warning("SAM3 request failed: %s", e)
    return None


def track(video_id: str, start: float, end: float,
          prompts: list[str]) -> Optional[dict]:
    """tracks keyed by concept: [{instance_id, frames:[{t, box}]}]."""
    job = _run_job(f"/videos/{video_id}/track", {
        "start": round(start, 2), "end": round(end, 2),
        "prompts": prompts[:8], "fps": config.SAM3_TRACK_FPS,
    })
    return job.get("tracks") if job else None


def find(video_id: str, prompts: list[str]) -> Optional[dict]:
    """moments keyed by concept: [{start, end, peak_conf, peak_t}]."""
    job = _run_job(f"/videos/{video_id}/find", {
        "prompts": prompts[:8], "fps": config.SAM3_FIND_FPS,
        "min_conf": config.SAM3_MIN_CONF,
    })
    return job.get("moments") if job else None


def _fmt(sec: float) -> str:
    return f"{int(sec) // 60}:{int(sec) % 60:02d}"


def derive_events(tracks: dict, start: float, end: float
                  ) -> tuple[list[str], Optional[float]]:
    """Raw tracks -> editor-readable event strings + the primary subject's
    median horizontal center (0-1) for crop placement."""
    events: list[str] = []
    best_area = 0.0
    primary_cxs: list[float] = []

    for concept, instances in (tracks or {}).items():
        visible = [i for i in instances if i.get("frames")]
        if not visible:
            continue
        if len(visible) > 1:
            events.append(f"{len(visible)} {concept}s in frame")
        for inst in visible:
            frames = inst["frames"]
            t0, t1 = frames[0]["t"], frames[-1]["t"]
            areas = [f["box"][2] * f["box"][3] for f in frames]
            mean_area = sum(areas) / len(areas)
            if t0 > start + 2.0:
                events.append(f"{concept} enters at {_fmt(t0)}")
            if t1 < end - 2.0:
                events.append(f"{concept} exits at {_fmt(t1)}")
            if max(areas) > 0.22:
                events.append(f"{concept} close-up")
            if mean_area > best_area:
                best_area = mean_area
                primary_cxs = sorted(f["box"][0] for f in frames)

    # convergence: any two instances whose distance shrinks by half
    all_inst = [(c, i) for c, ins in (tracks or {}).items()
                for i in ins if i.get("frames")]
    for a in range(len(all_inst)):
        for b in range(a + 1, len(all_inst)):
            fa = {round(f["t"], 2): f for f in all_inst[a][1]["frames"]}
            fb = {round(f["t"], 2): f for f in all_inst[b][1]["frames"]}
            shared = sorted(set(fa) & set(fb))
            if len(shared) < 3:
                continue
            def dist(t):
                ba, bb = fa[t]["box"], fb[t]["box"]
                return ((ba[0] - bb[0]) ** 2 + (ba[1] - bb[1]) ** 2) ** 0.5
            if dist(shared[-1]) < 0.5 * dist(shared[0]):
                events.append(
                    f"{all_inst[a][0]} and {all_inst[b][0]} converge")
                break
        else:
            continue
        break

    cx = primary_cxs[len(primary_cxs) // 2] if primary_cxs else None
    return events[:6], cx


def enrich_candidates(lib: VideoLibrary, video_id: str, candidates,
                      prompts: list[str]) -> None:
    """Track the top candidate windows, append visual events to their
    signal summaries (what Claude scores against), cache cx for cropping."""
    state = _load_state(lib)
    windows = state.setdefault("windows", {})
    todo = sorted(candidates, key=lambda c: -c.interest
                  )[:config.SAM3_MAX_TRACK_WINDOWS]
    for c in todo:
        key = f"{c.start:.1f}-{c.end:.1f}"
        if key in windows:
            cached = windows[key]
        else:
            tracks = track(video_id, c.start, c.end, prompts)
            if tracks is None:
                continue
            events, cx = derive_events(tracks, c.start, c.end)
            cached = {"events": events, "cx": cx}
            windows[key] = cached
            _save_state(lib, state)
        if cached["events"] and "visual:" not in c.signal_summary:
            c.signal_summary += "; visual: " + ", ".join(cached["events"])


def crop_cx(lib: VideoLibrary, start: float, end: float) -> Optional[float]:
    """Cached primary-subject center for a clip window (≥50% overlap)."""
    state = _load_state(lib)
    best = None
    best_overlap = 0.0
    for key, w in state.get("windows", {}).items():
        try:
            ws, we = (float(x) for x in key.split("-"))
        except ValueError:
            continue
        overlap = min(we, end) - max(ws, start)
        if overlap > 0.5 * (end - start) and overlap > best_overlap:
            best_overlap = overlap
            best = w.get("cx")
    return best


def subject_boxes(lib: VideoLibrary, meta, start: float,
                  end: float) -> "Optional[list[tuple]]":
    """Tracked primary-subject boxes for the mask effects (docs/13
    Pillar B). Returns [(t_rel, cx, cy, w, h)] normalized, or None when
    the service is down / nothing tracks — effects skip gracefully."""
    if not available():
        return None
    vid = ensure_video(lib, meta)
    if not vid:
        return None
    prompts = ["person"]
    try:
        prof = lib.read_json(lib.video_profile)
        prompts = (prof.get("visual_subjects") or prompts)[:4]
    except Exception:
        pass
    tracks = track(vid, start, end, prompts) or {}
    best, best_score = None, 0.0
    for insts in tracks.values():
        for inst in insts:
            frames = inst.get("frames") or []
            if len(frames) < 3:
                continue
            area = sum(f["box"][2] * f["box"][3] for f in frames) / len(frames)
            score = len(frames) * area
            if score > best_score:
                best, best_score = frames, score
    if not best:
        return None
    return [(f["t"] - start, *f["box"]) for f in best]
