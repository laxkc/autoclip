"""Stage 3 — Transcribe: faster-whisper with word timestamps (docs/03).

Empty transcript is a valid result (pure animal footage, no speech).
"""

from __future__ import annotations

from typing import Callable, Optional

from .. import config
from ..library import VideoLibrary
from ..schemas import Transcript, TranscriptSegment, Word


def run(lib: VideoLibrary, fast: bool = False, force: bool = False,
        progress: Optional[Callable[[float], None]] = None) -> Transcript:
    """progress receives the transcribed fraction (0-1) as whisper streams
    segments — this stage dominates wall-clock time (docs/03)."""
    if lib.transcript.exists() and not force:
        return Transcript.model_validate(lib.read_json(lib.transcript))

    from faster_whisper import WhisperModel  # deferred: heavy import

    model_name = config.WHISPER_MODEL_FAST if fast else config.WHISPER_MODEL
    model = WhisperModel(model_name, compute_type=config.WHISPER_COMPUTE_TYPE)

    segments_iter, info = model.transcribe(
        str(lib.audio), word_timestamps=True, vad_filter=True,
    )

    segments = []
    for seg in segments_iter:
        words = [Word(word=w.word.strip(), start=w.start, end=w.end)
                 for w in (seg.words or [])]
        segments.append(TranscriptSegment(
            start=seg.start, end=seg.end, text=seg.text.strip(), words=words,
        ))
        if progress and info.duration:
            progress(min(1.0, seg.end / info.duration))

    transcript = Transcript(
        language=info.language or "", model=model_name, segments=segments,
    )
    lib.write_model(lib.transcript, transcript)
    return transcript
