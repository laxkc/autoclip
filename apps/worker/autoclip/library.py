"""Video library management: folder layout under ~/AutoClip/library/{video_id}.

Artifact read/write helpers keep stages idempotent — a stage checks
`exists()` for its artifact and skips itself unless forced (docs/03).
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel

from . import config


def make_video_id(source: Path) -> str:
    h = hashlib.sha1()
    stat = source.stat()
    h.update(f"{source.name}:{stat.st_size}".encode())
    return f"v_{datetime.now():%Y%m%d}_{h.hexdigest()[:8]}"


class VideoLibrary:
    def __init__(self, video_id: str):
        self.video_id = video_id
        self.root = config.LIBRARY_DIR / video_id
        self.clips_dir = self.root / "clips"
        self.frames_dir = self.root / "frames"

    def ensure_dirs(self) -> None:
        self.clips_dir.mkdir(parents=True, exist_ok=True)
        self.frames_dir.mkdir(parents=True, exist_ok=True)

    # artifact paths (docs/02 layout)
    @property
    def source(self) -> Path: return self.root / "source.mp4"
    @property
    def meta(self) -> Path: return self.root / "meta.json"
    @property
    def audio(self) -> Path: return self.root / "audio.wav"
    @property
    def loudness(self) -> Path: return self.root / "loudness.json"
    @property
    def transcript(self) -> Path: return self.root / "transcript.json"
    @property
    def scenes(self) -> Path: return self.root / "scenes.json"
    @property
    def signals(self) -> Path: return self.root / "signals.json"
    @property
    def candidates(self) -> Path: return self.root / "candidates.json"
    @property
    def llm_scores(self) -> Path: return self.root / "llm_scores.json"
    @property
    def video_profile(self) -> Path: return self.root / "video_profile.json"
    @property
    def mined_moments(self) -> Path: return self.root / "mined_moments.json"

    def write_model(self, path: Path, model: BaseModel) -> None:
        path.write_text(model.model_dump_json(indent=2))

    def read_json(self, path: Path) -> dict:
        return json.loads(path.read_text())
