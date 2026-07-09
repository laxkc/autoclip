"""Word-timed ASS subtitle generation (docs/03 stage 8, step 3-4).

Viral style: 2-3 words per line, bold white with black outline, karaoke
fill turns the active word yellow. The hook overlay is a top-aligned ASS
event for the first HOOK_OVERLAY_SEC — using ASS for it avoids drawtext
font issues on macOS.
"""

from __future__ import annotations

from . import config
from .schemas import Transcript, Word

ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,Arial,110,&H0000FFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,8,2,2,60,60,340,1
Style: Hook,Arial,88,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,3,6,0,8,60,60,140,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _ts(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int(sec % 3600 // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _escape(text: str) -> str:
    return text.replace("{", "(").replace("}", ")").replace("\n", " ")


def _lines(words: list[Word], per_line: int = 3) -> list[list[Word]]:
    return [words[i:i + per_line] for i in range(0, len(words), per_line)]


def build_ass(transcript: Transcript, clip_start: float, clip_end: float,
              hook: str) -> str:
    """ASS content for one clip; timestamps relative to the trimmed clip."""
    events: list[str] = []

    if hook:
        events.append(
            f"Dialogue: 1,{_ts(0)},{_ts(config.HOOK_OVERLAY_SEC)},Hook,,0,0,0,,"
            f"{_escape(hook.upper())}"
        )

    clip_words = [
        w for seg in transcript.segments for w in seg.words
        if w.start >= clip_start - 0.2 and w.end <= clip_end + 0.2
    ]
    for line in _lines(clip_words):
        start = line[0].start - clip_start
        end = line[-1].end - clip_start
        parts = []
        for w in line:
            dur_cs = max(1, int((w.end - w.start) * 100))
            parts.append(f"{{\\kf{dur_cs}}}{_escape(w.word)}")
        events.append(
            f"Dialogue: 0,{_ts(start)},{_ts(end)},Caption,,0,0,0,,"
            + " ".join(parts)
        )

    return ASS_HEADER + "\n".join(events) + "\n"
