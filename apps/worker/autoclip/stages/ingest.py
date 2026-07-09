"""Stage 1 — Ingest: copy source into the library, probe metadata (docs/03)."""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from .. import config
from ..library import VideoLibrary
from ..schemas import RightsStatus, VideoMeta


class RightsError(RuntimeError):
    """Raised when an analysis_only video reaches a rendering/export path."""


def ffprobe(path: Path) -> dict:
    _, ffprobe_bin = config.ffmpeg_paths()
    out = subprocess.run(
        [ffprobe_bin, "-v", "error", "-print_format", "json",
         "-show_format", "-show_streams", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout
    return json.loads(out)


def run(lib: VideoLibrary, source: Path, title: str,
        rights_status: RightsStatus, rights_note: str = "",
        force: bool = False) -> VideoMeta:
    if lib.meta.exists() and not force:
        return VideoMeta.model_validate(lib.read_json(lib.meta))

    lib.ensure_dirs()
    if not lib.source.exists() or force:
        shutil.copy2(source, lib.source)

    probe = ffprobe(lib.source)
    vstream = next(s for s in probe["streams"] if s["codec_type"] == "video")
    num, den = (vstream.get("avg_frame_rate") or "30/1").split("/")
    fps = float(num) / float(den) if float(den) else 30.0

    meta = VideoMeta(
        video_id=lib.video_id,
        title=title,
        rights_status=rights_status,
        rights_note=rights_note,
        duration=float(probe["format"]["duration"]),
        fps=fps,
        width=int(vstream["width"]),
        height=int(vstream["height"]),
        video_codec=vstream.get("codec_name", ""),
        created_at=datetime.now().isoformat(timespec="seconds"),
    )
    lib.write_model(lib.meta, meta)
    return meta
