"""Stage 8 — Render: trim, 9:16 crop, subtitles, hook, loudnorm, encode.

Rights gate enforced HERE (docs/01): analysis_only videos never render.
Falls back from h264_videotoolbox to libx264 if the hardware encoder fails.
"""

from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime

from .. import config, subtitles
from ..library import VideoLibrary
from ..schemas import ClipVerdict, Signals, Transcript, VideoMeta
from .ingest import RightsError


def subject_crop_offset(signals: "Signals", meta: VideoMeta,
                        start: float, end: float) -> int:
    """Crop X offset (px) that centers the 9:16 window on the median
    detected subject position over the clip. 0 when no subject data."""
    cx_col = signals.columns.get("subject_cx")
    presence = signals.columns.get("subject_presence")
    if not cx_col or not presence:
        return 0
    lo = max(0, int(start))
    hi = min(len(cx_col), int(end) + 1)
    vals = [cx for cx, p in zip(cx_col[lo:hi], presence[lo:hi]) if p > 0]
    if not vals:
        return 0
    cx = sorted(vals)[len(vals) // 2]
    scale = config.RENDER_HEIGHT / meta.height
    margin = max(0.0, meta.width * scale - config.RENDER_WIDTH)
    offset = (cx - 0.5) * margin
    return int(max(-margin / 2, min(margin / 2, offset)))


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "clip"


def _run_ffmpeg(args: list[str]) -> None:
    proc = subprocess.run(args, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {proc.stderr[-800:]}")


def render_clip(lib: VideoLibrary, meta: VideoMeta, transcript: Transcript,
                verdict: ClipVerdict, start: float, end: float,
                index: int, crop_x_offset: int = 0) -> str:
    if meta.rights_status == "analysis_only":
        raise RightsError(
            "video is analysis_only — rendering and export are not permitted")

    duration = end - start
    name = f"clip_{index:02d}_{_slug(verdict.clip_type)}_{duration:.0f}s.mp4"
    out = lib.clips_dir / name

    ass_path = lib.clips_dir / f"clip_{index:02d}.ass"
    ass_path.write_text(
        subtitles.build_ass(transcript, start, end, verdict.hook))

    w, h = config.RENDER_WIDTH, config.RENDER_HEIGHT
    # escape for filtergraph: ' and : inside the ass path
    ass_arg = str(ass_path).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
    vf = (
        f"scale={w}:{h}:force_original_aspect_ratio=increase,"
        f"crop={w}:{h}:x=(iw-ow)/2+{crop_x_offset}:y=(ih-oh)/2,"
        f"ass='{ass_arg}'"
    )

    def cmd(encoder: str) -> list[str]:
        video_opts = (["-c:v", encoder, "-b:v", config.RENDER_BITRATE]
                      if encoder == "h264_videotoolbox"
                      else ["-c:v", encoder, "-crf", "20", "-preset", "fast"])
        ffmpeg_bin, _ = config.ffmpeg_paths()
        return [
            ffmpeg_bin, "-y", "-v", "error",
            "-ss", f"{start:.3f}", "-t", f"{duration:.3f}",
            "-i", str(lib.source),
            "-vf", vf, "-af", config.LOUDNORM,
            *video_opts,
            "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart",
            str(out),
        ]

    try:
        _run_ffmpeg(cmd(config.VIDEO_ENCODER))
    except RuntimeError:
        _run_ffmpeg(cmd("libx264"))

    sidecar = lib.clips_dir / f"clip_{index:02d}.json"
    sidecar.write_text(json.dumps({
        "clip_id": f"clip_{index:02d}",
        "video_id": lib.video_id,
        "start": round(start, 2), "end": round(end, 2),
        "clip_type": verdict.clip_type,
        "score": verdict.score,
        "hook": verdict.hook,
        "caption": verdict.caption,
        "title_suggestion": verdict.title_suggestion,
        "reason": verdict.reason,
        "format": "9:16",
        "crop_x_offset": crop_x_offset,
        "subtitle_style": "viral_bold",
        "output": name,
        "rendered_at": datetime.now().isoformat(timespec="seconds"),
    }, indent=2))
    return str(out)
