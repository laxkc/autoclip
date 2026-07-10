"""Word-timed ASS subtitle generation, layout-aware (docs/03, docs/11).

Viral style: 2-3 words per line, bold white with black outline, karaoke
fill turns the active word yellow. Text respects platform safe zones
(hooks below the top ~8%, captions above the bottom ~17%).

Per layout (docs/11):
- crop / blur: hook card for the first HOOK_OVERLAY_SEC, captions lower third
- headline:    hook is LARGE and persists the whole clip in the top panel;
               captions sit just under the centered video
- stack:       captions ride the seam between the two speaker panels
"""

from __future__ import annotations

from . import config
from .schemas import Transcript, Word

HEADER_TOP = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
"""

EVENTS_HEADER = """
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

# Alignment: 2=bottom-center, 8=top-center. MarginV is from that edge.
STYLES = {
    "crop": {
        "caption": "Style: Caption,Arial,110,&H0000FFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,8,2,2,60,60,340,1",
        "hook": "Style: Hook,Arial,88,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,3,6,0,8,60,60,160,1",
        "hook_persists": False,
    },
    "blur": {
        "caption": "Style: Caption,Arial,110,&H0000FFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,8,2,2,60,60,340,1",
        "hook": "Style: Hook,Arial,88,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,3,6,0,8,60,60,160,1",
        "hook_persists": False,
    },
    "headline": {
        # captions just below the centered 16:9 video (video bottom ~1200)
        "caption": "Style: Caption,Arial,96,&H0000FFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,7,2,2,60,60,500,1",
        # the headline IS the layout: big, wrapping, whole-clip duration
        "hook": "Style: Hook,Arial,116,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,5,2,8,70,70,170,1",
        "hook_persists": True,
    },
    "stack": {
        # captions ride the seam (bottom margin 985 → just above y=960)
        "caption": "Style: Caption,Arial,100,&H0000FFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,8,2,2,60,60,905,1",
        "hook": "Style: Hook,Arial,80,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,3,6,0,8,60,60,160,1",
        "hook_persists": False,
    },
}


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
              hook: str, layout: str = "crop") -> str:
    """ASS content for one clip; timestamps relative to the trimmed clip."""
    style = STYLES.get(layout, STYLES["crop"])
    events: list[str] = []

    if hook:
        hook_end = (clip_end - clip_start if style["hook_persists"]
                    else config.HOOK_OVERLAY_SEC)
        events.append(
            f"Dialogue: 1,{_ts(0)},{_ts(hook_end)},Hook,,0,0,0,,"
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

    return (HEADER_TOP + style["caption"] + "\n" + style["hook"]
            + EVENTS_HEADER + "\n".join(events) + "\n")
