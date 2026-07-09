"""Stage 5 — Signals: aligned per-second feature track (docs/03, docs/05).

Columns: audio_energy, audio_spike, silence, motion, scene_change,
speech_density. All normalized 0-1 over the video. Additive schema —
Phase 4 appends YOLO columns.
"""

from __future__ import annotations

import numpy as np

from .. import config
from ..library import VideoLibrary
from ..schemas import SceneList, Signals, Transcript, VideoMeta


def _normalize(col: np.ndarray) -> np.ndarray:
    span = col.max() - col.min()
    if span < 1e-9:
        return np.zeros_like(col)
    return (col - col.min()) / span


def _motion_per_second(lib: VideoLibrary, n_seconds: int) -> np.ndarray:
    """Grayscale frame-diff sampled at MOTION_SAMPLE_FPS, max per second."""
    import cv2  # deferred: heavy import

    cap = cv2.VideoCapture(str(lib.source))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    step = max(1, round(fps / config.MOTION_SAMPLE_FPS))

    motion = np.zeros(n_seconds)
    prev = None
    frame_idx = 0
    while True:
        ok = cap.grab()
        if not ok:
            break
        if frame_idx % step == 0:
            ok, frame = cap.retrieve()
            if not ok:
                break
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            gray = cv2.resize(gray, (160, 90))
            if prev is not None:
                sec = min(int(frame_idx / fps), n_seconds - 1)
                diff = float(np.mean(cv2.absdiff(gray, prev)))
                motion[sec] = max(motion[sec], diff)
            prev = gray
        frame_idx += 1
    cap.release()
    return motion


def _subjects_per_second(lib: VideoLibrary, n_seconds: int) -> dict[str, np.ndarray]:
    """YOLOv8n at ~1fps: animal/person presence, largest-box size, and the
    horizontal center of the biggest subject (drives 9:16 crop placement).
    Returns empty dict if ultralytics is unavailable or disabled."""
    if not config.SUBJECTS_ENABLED:
        return {}
    try:
        from ultralytics import YOLO
    except ImportError:
        return {}
    import cv2

    # keep weights under ~/AutoClip/models, not the CWD ultralytics defaults to
    models_dir = config.AUTOCLIP_HOME / "models"
    models_dir.mkdir(parents=True, exist_ok=True)
    local = models_dir / config.YOLO_MODEL
    model = YOLO(str(local) if local.exists() else config.YOLO_MODEL)
    cap = cv2.VideoCapture(str(lib.source))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    step = max(1, round(fps / config.YOLO_SAMPLE_FPS))

    presence = np.zeros(n_seconds)
    size = np.zeros(n_seconds)
    cx = np.full(n_seconds, 0.5)
    frame_idx = 0
    while True:
        ok = cap.grab()
        if not ok:
            break
        if frame_idx % step == 0:
            ok, frame = cap.retrieve()
            if not ok:
                break
            sec = min(int(frame_idx / fps), n_seconds - 1)
            res = model.predict(frame, conf=config.YOLO_CONF,
                                classes=list(config.SUBJECT_CLASSES),
                                verbose=False)[0]
            if len(res.boxes):
                areas = ((res.boxes.xyxy[:, 2] - res.boxes.xyxy[:, 0])
                         * (res.boxes.xyxy[:, 3] - res.boxes.xyxy[:, 1]))
                best = int(areas.argmax())
                h, w = frame.shape[:2]
                box = res.boxes.xyxy[best]
                is_animal = int(res.boxes.cls[best]) in config.ANIMAL_CLASSES
                presence[sec] = 1.0 if is_animal else 0.6
                size[sec] = float(areas[best]) / (w * h)
                cx[sec] = float((box[0] + box[2]) / 2 / w)
        frame_idx += 1
    cap.release()
    return {"subject_presence": presence, "subject_size": size,
            "subject_cx": cx}


def run(lib: VideoLibrary, meta: VideoMeta, transcript: Transcript,
        scene_list: SceneList, force: bool = False) -> Signals:
    if lib.signals.exists() and not force:
        cached = Signals.model_validate(lib.read_json(lib.signals))
        if "subject_cx" in cached.columns or not config.SUBJECTS_ENABLED:
            return cached
        # pre-Phase-4 artifact: add the subject columns, keep the rest
        subj = _subjects_per_second(lib, cached.seconds)
        for name, col in subj.items():
            raw = _normalize(col) if name == "subject_size" else col
            cached.columns[name] = [round(float(v), 4) for v in raw]
        lib.write_model(lib.signals, cached)
        return cached

    n = max(1, int(np.ceil(meta.duration)))

    # audio_energy: 0.5s RMS windows -> per-second mean
    loud = lib.read_json(lib.loudness)
    rms = np.array(loud["rms"], dtype=np.float64)
    per_win = int(1 / loud["window_sec"])
    energy = np.zeros(n)
    for sec in range(n):
        chunk = rms[sec * per_win:(sec + 1) * per_win]
        energy[sec] = chunk.mean() if len(chunk) else 0.0

    # audio_spike: positive delta vs rolling average
    spike = np.zeros(n)
    w = config.AUDIO_SPIKE_ROLLING_SEC
    for sec in range(n):
        baseline = energy[max(0, sec - w):sec].mean() if sec else energy[0]
        spike[sec] = max(0.0, energy[sec] - baseline)

    # silence: seconds not covered by any speech segment
    silence = np.ones(n)
    for seg in transcript.segments:
        silence[int(seg.start):min(int(np.ceil(seg.end)) + 1, n)] = 0.0

    # speech_density: words per second
    density = np.zeros(n)
    for seg in transcript.segments:
        for word in seg.words:
            sec = min(int(word.start), n - 1)
            density[sec] += 1

    # scene_change: 1.0 at boundary seconds
    scene_change = np.zeros(n)
    for scene in scene_list.scenes[1:]:
        scene_change[min(int(scene.start), n - 1)] = 1.0

    motion = _motion_per_second(lib, n)

    columns = {
        "audio_energy": [round(v, 4) for v in _normalize(energy)],
        "audio_spike": [round(v, 4) for v in _normalize(spike)],
        "silence": [round(v, 4) for v in silence],
        "motion": [round(v, 4) for v in _normalize(motion)],
        "scene_change": [round(v, 4) for v in scene_change],
        "speech_density": [round(v, 4) for v in _normalize(density)],
    }
    for name, col in _subjects_per_second(lib, n).items():
        raw = _normalize(col) if name == "subject_size" else col
        columns[name] = [round(float(v), 4) for v in raw]

    signals = Signals(seconds=n, columns=columns)
    lib.write_model(lib.signals, signals)
    return signals
