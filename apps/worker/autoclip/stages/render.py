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


def _render_segment(lib: VideoLibrary, transcript: Transcript,
                    start: float, end: float, out: Path, hook: str,
                    crop_x_offset: int = 0) -> None:
    """Trim + 9:16 crop + subtitles + hook + loudnorm → one MP4 segment.
    Identical encode settings across segments so concat can stream-copy."""
    duration = end - start
    ass_path = out.with_suffix(".ass")
    ass_path.write_text(subtitles.build_ass(transcript, start, end, hook))

    w, h = config.RENDER_WIDTH, config.RENDER_HEIGHT
    # escape for filtergraph: ' and : inside the ass path
    ass_arg = str(ass_path).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
    # lanczos: sharpest practical scaler — 720p sources upscale 2.7x to
    # reach 1080x1920, so scaler quality is where detail lives or dies
    vf = (
        f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={w}:{h}:x=(iw-ow)/2+{crop_x_offset}:y=(ih-oh)/2,"
        f"ass='{ass_arg}'"
    )

    def cmd(encoder: str) -> list[str]:
        video_opts = (["-c:v", encoder, "-b:v", config.RENDER_BITRATE]
                      if encoder == "h264_videotoolbox"
                      else ["-c:v", encoder, "-crf", config.LIBX264_CRF,
                            "-preset", "slow"])
        ffmpeg_bin, _ = config.ffmpeg_paths()
        return [
            ffmpeg_bin, "-y", "-v", "error",
            "-ss", f"{start:.3f}", "-t", f"{duration:.3f}",
            "-i", str(lib.source),
            "-vf", vf, "-af", config.LOUDNORM,
            *video_opts,
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-r", "30", "-movflags", "+faststart",
            str(out),
        ]

    try:
        _run_ffmpeg(cmd(config.VIDEO_ENCODER))
    except RuntimeError:
        _run_ffmpeg(cmd("libx264"))


def render_clip(lib: VideoLibrary, meta: VideoMeta, transcript: Transcript,
                verdict: ClipVerdict, start: float, end: float,
                index: int, crop_x_offset: int = 0) -> str:
    if meta.rights_status == "analysis_only":
        raise RightsError(
            "video is analysis_only — rendering and export are not permitted")

    duration = end - start
    name = f"clip_{index:02d}_{_slug(verdict.clip_type)}_{duration:.0f}s.mp4"
    out = lib.clips_dir / name
    _render_segment(lib, transcript, start, end, out, verdict.hook,
                    crop_x_offset)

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


def render_plan(lib: VideoLibrary, meta: VideoMeta, transcript: Transcript,
                plan: dict, clips_by_id: dict[int, dict],
                signals=None) -> list[str]:
    """Phase 7b (docs/09): render a content plan.
    compilation → segments rendered uniformly then concat-copied into ONE
    MP4 (hard cuts, hook card on the first beat). series → one MP4 per part
    with "PART n:" hooks. Returns output paths."""
    if meta.rights_status == "analysis_only":
        raise RightsError(
            "video is analysis_only — rendering and export are not permitted")

    ffmpeg_bin, _ = config.ffmpeg_paths()
    seg_paths: list[Path] = []
    n_parts = len(plan["segments"])
    for i, seg in enumerate(plan["segments"]):
        clip = clips_by_id.get(seg["clip_id"])
        if not clip:
            continue
        # clamp the beat inside its clip; keep beats sane (3s minimum)
        start = max(clip["start_time"], float(seg["start"]))
        end = min(clip["end_time"], float(seg["end"]))
        if end - start < 3.0:
            start, end = clip["start_time"], clip["end_time"]
        crop_x = 0
        if signals is not None:
            crop_x = subject_crop_offset(signals, meta, start, end)
        if plan["kind"] == "series":
            hook = f"PART {i + 1}/{n_parts}: {clip.get('hook') or plan['hook']}"
        else:
            hook = plan["hook"] if i == 0 else ""
        seg_out = lib.clips_dir / f"plan_{plan['id']}_seg{i:02d}.mp4"
        _render_segment(lib, transcript, start, end, seg_out, hook, crop_x)
        seg_paths.append(seg_out)

    if not seg_paths:
        raise RuntimeError("plan had no renderable segments")

    if plan["kind"] == "series":
        finals = []
        for i, p in enumerate(seg_paths):
            final = lib.clips_dir / (
                f"plan_{plan['id']}_{_slug(plan['category_slug'])}"
                f"_part{i + 1}.mp4")
            p.rename(final)
            finals.append(str(final))
        return finals

    # compilation: concat with stream copy (segments share encode params)
    concat_list = lib.clips_dir / f"plan_{plan['id']}_concat.txt"
    concat_list.write_text(
        "".join(f"file '{p}'\n" for p in seg_paths))
    out = lib.clips_dir / (
        f"plan_{plan['id']}_{_slug(plan['category_slug'])}_compilation.mp4")
    _run_ffmpeg([
        ffmpeg_bin, "-y", "-v", "error", "-f", "concat", "-safe", "0",
        "-i", str(concat_list), "-c", "copy",
        "-movflags", "+faststart", str(out),
    ])
    for p in seg_paths:
        p.unlink(missing_ok=True)
        p.with_suffix(".ass").unlink(missing_ok=True)
    concat_list.unlink(missing_ok=True)
    return [str(out)]
