"""Central configuration: paths, models, signal weights, Claude invocation.

Values here are the knobs referenced throughout docs/. Environment overrides
use the AUTOCLIP_ prefix (e.g. AUTOCLIP_HOME, AUTOCLIP_CLAUDE_BINARY).
"""

from __future__ import annotations

import functools
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

AUTOCLIP_HOME = Path(os.environ.get("AUTOCLIP_HOME", Path.home() / "AutoClip"))
LIBRARY_DIR = AUTOCLIP_HOME / "library"

# --- transcription (docs/03 stage 3) ---
WHISPER_MODEL = "medium"
WHISPER_MODEL_FAST = "tiny"
WHISPER_COMPUTE_TYPE = "int8"

# --- scene detection (docs/03 stage 4) ---
SCENE_THRESHOLD = 27.0

# --- signals (docs/03 stage 5) ---
MOTION_SAMPLE_FPS = 2.0
LOUDNESS_WINDOW_SEC = 0.5
AUDIO_SPIKE_ROLLING_SEC = 10

# --- subject detection (docs/03 stage 5, Phase 4) ---
SUBJECTS_ENABLED = os.environ.get("AUTOCLIP_SUBJECTS", "1") != "0"
YOLO_MODEL = "yolov8n.pt"
YOLO_SAMPLE_FPS = 1.0
YOLO_CONF = 0.35
# COCO ids: person + all animal classes
SUBJECT_CLASSES = {0, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23}
ANIMAL_CLASSES = SUBJECT_CLASSES - {0}

# --- candidate generation (docs/03 stage 6) ---
MIN_CLIP_SEC = 15.0
MAX_CLIP_SEC = 60.0
MERGE_GAP_SEC = 3.0
MAX_BORING_RATIO = 0.40
BORING_MOTION_MAX = 0.10  # normalized motion below this counts as static
CANDIDATE_POOL = 15  # best10 preset overrides to 25
EXCERPT_CONTEXT_SEC = 10.0

# --- Claude reasoning (docs/04) ---
CLAUDE_BINARY = os.environ.get("AUTOCLIP_CLAUDE_BINARY", "claude")
CLAUDE_MODEL = os.environ.get("AUTOCLIP_CLAUDE_MODEL", "sonnet")
CLAUDE_TIMEOUT_SEC = 300
CLAUDE_MAX_RETRIES = 2
CLAUDE_RETRY_BACKOFF_SEC = 15  # transient failures (rate pressure) need air
SCORING_BATCH_SIZE = 14  # verdicts per call — 40 in one call exceeds timeouts

# --- SAM 3 visual tracking service (docs/10; user-hosted cloud GPU) ---
SAM3_URL = os.environ.get("AUTOCLIP_SAM3_URL", "http://localhost:8001").rstrip("/")
SAM3_TRACK_FPS = 2          # cheap default; the L4 processes ~3-4 fps
SAM3_FIND_FPS = 0.5
SAM3_MIN_CONF = 0.4
SAM3_MAX_TRACK_WINDOWS = 12  # per video — the GPU is serial
SAM3_POLL_SEC = 3
SAM3_JOB_TIMEOUT_SEC = 420
SAM3_SPEECH_COVERAGE_MAX = 0.25  # visual layer engages below this

# --- render (docs/03 stage 8) ---
RENDER_WIDTH = 1080
RENDER_HEIGHT = 1920
RENDER_BITRATE = "12M"   # 1080x1920@30 headroom — platforms re-encode anyway
LIBX264_CRF = "18"       # visually lossless fallback encoder setting
VIDEO_ENCODER = "h264_videotoolbox"  # falls back to libx264 if unavailable
HOOK_OVERLAY_SEC = 2.5
CAPTION_STYLE_DEFAULT = "hormozi"   # the recognized pro standard (docs/11)
MOTION_ZOOM = os.environ.get("AUTOCLIP_ZOOM", "1") != "0"   # subtle 1.0->1.06
PROGRESS_BAR = os.environ.get("AUTOCLIP_PROGRESS", "1") != "0"
LOUDNORM = "loudnorm=I=-16:TP=-1.5:LRA=11"

# --- effects & audio suite (docs/13, Phase 10) ---
MUSIC_DIR = AUTOCLIP_HOME / "music"   # user-supplied royalty-free files
MUSIC_MOODS = ["chill", "upbeat", "tense", "emotional"]
MUSIC_VOLUME = 0.22
PUNCH_ZOOM = 0.13     # punch strength added to zoom factor
PUNCH_SEC = 0.35
PUNCH_MAX = 4
PUNCH_SPIKE_MIN = 0.6
PLAN_XFADE_SEC = 0.25
CAPTION_LANGS = ["es", "fr", "de", "pt", "hi", "ja"]

SETTINGS_PATH = AUTOCLIP_HOME / "settings.json"


def runtime_settings() -> dict:
    """User-tunable brand defaults (docs/12), read fresh at render time.
    Env vars remain hard overrides; this file is the UI-editable layer."""
    import json
    defaults = {
        "caption_style_default": CAPTION_STYLE_DEFAULT,
        "motion_zoom": MOTION_ZOOM,
        "progress_bar": PROGRESS_BAR,
    }
    try:
        defaults.update(json.loads(SETTINGS_PATH.read_text()))
    except (OSError, ValueError):
        pass
    return defaults


@functools.cache
def ffmpeg_paths() -> tuple[str, str]:
    """(ffmpeg, ffprobe) — system binaries if ffmpeg has libass (needed to
    burn subtitles), otherwise the bundled static-ffmpeg full build."""
    sys_ffmpeg = shutil.which("ffmpeg")
    sys_ffprobe = shutil.which("ffprobe")
    if sys_ffmpeg and sys_ffprobe:
        try:
            filters = subprocess.run(
                [sys_ffmpeg, "-hide_banner", "-filters"],
                capture_output=True, text=True, timeout=15,
            ).stdout
            if " ass " in filters:
                return sys_ffmpeg, sys_ffprobe
        except (subprocess.SubprocessError, OSError):
            pass
    from static_ffmpeg import run as static_run
    return static_run.get_or_fetch_platform_executables_else_raise()


@dataclass(frozen=True)
class Preset:
    """Signal weights + candidate pool + top-N per preset (docs/06)."""

    name: str
    weights: dict[str, float] = field(default_factory=dict)
    pool: int = CANDIDATE_POOL
    top_n: int = 5


# clip categories the auto mode organizes output into (docs/06)
CATEGORIES = ["funny_animal_reaction", "emotional_rescue", "educational_fact",
              "viral_moment", "action", "cute", "before_after"]
AUTO_TOP_PER_CATEGORY = 3
AUTO_MIN_SCORE = 5.0

# --- content lines / yield planning (docs/09, Phase 7a) ---
YIELD_SEC_PER_CLIP = 150     # ~2 clips per 5 min (Riverside benchmark)
YIELD_MIN_TOTAL = 6
YIELD_MAX_TOTAL = 30
LINE_MIN_CLIPS = 3           # a line worth keeping must fill at least this

PRESETS: dict[str, Preset] = {
    # default: balanced signal weights, big pool; Claude assigns each
    # candidate its best-fit category and we keep the top N per category
    "auto": Preset("auto", {
        "audio_spike": 0.20, "motion": 0.20, "audio_energy": 0.15,
        "speech_density": 0.20, "scene_change": 0.15, "silence": -0.15,
        "subject_presence": 0.10,
    }, pool=25, top_n=21),
    "funny": Preset("funny", {
        "audio_spike": 0.30, "motion": 0.30, "audio_energy": 0.15,
        "speech_density": 0.05, "scene_change": 0.20, "silence": -0.20, "subject_presence": 0.15,
    }),
    "emotional": Preset("emotional", {
        "audio_spike": 0.15, "motion": 0.15, "audio_energy": 0.20,
        "speech_density": 0.20, "scene_change": 0.10, "silence": -0.05, "subject_presence": 0.15,
    }),
    "educational": Preset("educational", {
        "audio_spike": 0.05, "motion": 0.05, "audio_energy": 0.10,
        "speech_density": 0.50, "scene_change": 0.05, "silence": -0.20, "subject_presence": 0.05,
    }),
    "viral": Preset("viral", {
        "audio_spike": 0.25, "motion": 0.25, "audio_energy": 0.15,
        "speech_density": 0.10, "scene_change": 0.20, "silence": -0.20, "subject_presence": 0.10,
    }),
    "best10": Preset("best10", {
        "audio_spike": 0.20, "motion": 0.20, "audio_energy": 0.15,
        "speech_density": 0.20, "scene_change": 0.15, "silence": -0.15, "subject_presence": 0.10,
    }, pool=25, top_n=10),
}
