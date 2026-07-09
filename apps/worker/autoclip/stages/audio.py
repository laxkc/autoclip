"""Stage 2 — Audio: extract 16 kHz mono WAV + RMS loudness track (docs/03)."""

from __future__ import annotations

import json
import subprocess
import wave

import numpy as np

from .. import config
from ..library import VideoLibrary


def run(lib: VideoLibrary, force: bool = False) -> None:
    if lib.loudness.exists() and lib.audio.exists() and not force:
        return

    ffmpeg_bin, _ = config.ffmpeg_paths()
    subprocess.run(
        [ffmpeg_bin, "-y", "-v", "error", "-i", str(lib.source),
         "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le",
         str(lib.audio)],
        check=True,
    )

    with wave.open(str(lib.audio), "rb") as w:
        rate = w.getframerate()
        samples = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)

    samples = samples.astype(np.float32) / 32768.0
    win = int(rate * config.LOUDNESS_WINDOW_SEC)
    n_windows = len(samples) // win
    rms = np.sqrt(
        (samples[: n_windows * win].reshape(n_windows, win) ** 2).mean(axis=1)
    )
    lib.loudness.write_text(json.dumps({
        "window_sec": config.LOUDNESS_WINDOW_SEC,
        "rms": [round(float(v), 5) for v in rms],
    }))
