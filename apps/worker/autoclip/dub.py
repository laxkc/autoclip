"""Voice dubbing (docs/15) — translate the clip's speech and re-voice it
with Microsoft Edge neural TTS (the engine the leading open-source
dubbing pipelines use). Free, 100+ languages, needs network.

v1 contract: the dub REPLACES the original speech track (the viral-dub
convention); segment timing is preserved by tempo-fitting each line into
its transcript window. Returns None on ANY failure — the render falls
back to the original audio.
"""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
from pathlib import Path

from . import config
from .library import VideoLibrary
from .llm import adapter
from .schemas import Transcript

log = logging.getLogger("autoclip.dub")

VOICES: dict[str, dict[str, str]] = {
    "ne": {"male": "ne-NP-SagarNeural", "female": "ne-NP-HemkalaNeural"},
    "hi": {"male": "hi-IN-MadhurNeural", "female": "hi-IN-SwaraNeural"},
    "en": {"male": "en-US-ChristopherNeural",
           "female": "en-US-JennyNeural"},
    "es": {"male": "es-ES-AlvaroNeural", "female": "es-ES-ElviraNeural"},
    "fr": {"male": "fr-FR-HenriNeural", "female": "fr-FR-DeniseNeural"},
    "de": {"male": "de-DE-ConradNeural", "female": "de-DE-KatjaNeural"},
}


def _dur(ffprobe: str, p: Path) -> float:
    out = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(p)], capture_output=True, text=True)
    try:
        return float(out.stdout.strip())
    except ValueError:
        return 0.0


def resolve_voice(lang: str, gender: str, style: str) -> tuple:
    """(voice, rate, pitch, post_chain) for a character (docs/15)."""
    from . import presets
    st = presets.voice_styles().get(style or "default") or {}
    voice = VOICES.get(lang, {}).get(gender) or VOICES.get(
        lang, {}).get("male")
    if lang == "en" and gender == "male" and st.get("en_voice"):
        voice = st["en_voice"]  # real voice swap where MS has a roster
    return (voice, st.get("rate", "+0%"), st.get("pitch", "+0Hz"),
            st.get("post", ""))


def synth(text: str, voice: str, rate: str, pitch: str,
          out: Path) -> bool:
    r = subprocess.run(
        ["edge-tts", f"--voice={voice}", f"--rate={rate}",
         f"--pitch={pitch}", f"--text={text}",
         f"--write-media={out}"],
        capture_output=True, text=True, timeout=60)
    return r.returncode == 0 and out.exists()


def build_dub(lib: VideoLibrary, transcript: Transcript, start: float,
              end: float, lang: str, out: Path,
              gender: str = "male",
              style: str = "default") -> "Path | None":
    voice, rate, pitch, post = resolve_voice(lang, gender, style)
    if not voice:
        return None
    segs = [s for s in transcript.segments
            if s.end > start + 0.2 and s.start < end - 0.2
            and s.text.strip()]
    if not segs:
        return None

    texts = [s.text.strip() for s in segs]
    translated = adapter.translate_dub(
        lib, f"dub{start:.1f}-{end:.1f}", texts, lang)
    if not translated:
        return None

    ffmpeg, ffprobe = config.ffmpeg_paths()
    work = out.parent / f".dub_{out.stem}"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    try:
        fitted: list[tuple[float, Path]] = []
        for i, (seg, text) in enumerate(zip(segs, translated)):
            if not text.strip():
                continue
            raw = work / f"{i}.mp3"
            if not synth(text.strip(), voice, rate, pitch, raw):
                log.warning("edge-tts failed on segment %d", i)
                return None
            slot = max(0.6, min(seg.end, end) - max(seg.start, start))
            tempo = max(0.7, min(_dur(ffprobe, raw) / slot, 1.6))
            fit = work / f"{i}.wav"
            subprocess.run(
                [ffmpeg, "-y", "-v", "error", "-i", str(raw),
                 "-af", f"atempo={tempo:.3f}"
                 + (f",{post}" if post else ""),
                 "-ar", "48000", "-ac", "1",
                 str(fit)], check=True, timeout=60)
            fitted.append((max(0.0, seg.start - start), fit))
        if not fitted:
            return None

        # assemble: each line delayed to its transcript offset, mixed
        inputs: list[str] = []
        graph = []
        for i, (offset, p) in enumerate(fitted):
            inputs += ["-i", str(p)]
            graph.append(
                f"[{i}:a]adelay={int(offset * 1000)}:all=1[d{i}]")
        mix = "".join(f"[d{i}]" for i in range(len(fitted)))
        graph.append(
            f"{mix}amix=inputs={len(fitted)}:normalize=0,"
            f"apad=whole_dur={end - start:.3f},"
            f"atrim=duration={end - start:.3f}[a]")
        subprocess.run(
            [ffmpeg, "-y", "-v", "error", *inputs,
             "-filter_complex", ";".join(graph), "-map", "[a]",
             "-ar", "48000", str(out)], check=True, timeout=120)
        return out if out.exists() else None
    except Exception as e:
        log.warning("dub build failed: %s", e)
        return None
    finally:
        shutil.rmtree(work, ignore_errors=True)


def cache_key_texts(lib: VideoLibrary) -> dict:
    """Debug helper: the dub translation cache lives in the same
    translations.json the caption path uses."""
    p = lib.root / "translations.json"
    return json.loads(p.read_text()) if p.exists() else {}
