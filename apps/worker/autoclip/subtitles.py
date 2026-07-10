"""Word-timed ASS subtitle generation — layout- and style-aware (docs/11).

Layouts (docs/11) control WHERE text sits; caption styles control HOW it
reads. Research-grounded styles (92% of mobile video plays muted — the
captions carry the video):

- `hormozi`  word-by-word snap, heavy uppercase, ONE keyword per phrase
             highlighted (yellow/green rotation), pop-in scale — the
             recognized pro standard for business/education/fitness clips
- `karaoke`  3-word lines, active word fills yellow as spoken (original)
- `minimal`  2026 "dynamic minimalism": mixed-case, medium weight, keyword
             bolded + tinted, no box, no noise

Text respects platform safe zones (hooks below top ~8%, captions above
bottom ~17%).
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

# layout → caption position (alignment, MarginV) + hook style/persistence
LAYOUT_POS = {
    "crop": {"cap_align": 2, "cap_margin": 340,
             "hook": "Style: Hook,Arial,88,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,3,6,0,8,60,60,160,1",
             "hook_persists": False},
    "blur": {"cap_align": 2, "cap_margin": 340,
             "hook": "Style: Hook,Arial,88,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,3,6,0,8,60,60,160,1",
             "hook_persists": False},
    "headline": {"cap_align": 2, "cap_margin": 500,
                 "hook": "Style: Hook,Arial,116,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,5,2,8,70,70,170,1",
                 "hook_persists": True},
    "stack": {"cap_align": 2, "cap_margin": 905,
              "hook": "Style: Hook,Arial,80,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,3,6,0,8,60,60,160,1",
              "hook_persists": False},
}

# hormozi keyword rotation (ASS colours are &HBBGGRR)
EMPHASIS_COLOURS = ["&H0000E5FF&", "&H0005FF2C&", "&H000090FF&"]  # yellow, green, orange


def _ts(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int(sec % 3600 // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _escape(text: str) -> str:
    return text.replace("{", "(").replace("}", ")").replace("\n", " ")


def _groups(words: list[Word], per: int) -> list[list[Word]]:
    return [words[i:i + per] for i in range(0, len(words), per)]


def _keyword_index(group: list[Word]) -> int:
    """The word the eye should anchor on: longest content word."""
    return max(range(len(group)), key=lambda i: len(group[i].word))


def caption_groups(transcript: Transcript, clip_start: float,
                   clip_end: float, caption_style: str) -> list[list[Word]]:
    """The display groups a clip's captions are built from — exposed so
    translation (docs/13) can map one translated string per group."""
    words = [
        w for seg in transcript.segments for w in seg.words
        if w.start >= clip_start - 0.2 and w.end <= clip_end + 0.2
    ]
    per = 2 if caption_style == "hormozi" else 4 if caption_style == "minimal" else 3
    return _groups(words, per)


def _translated_events(groups: list[list[Word]], translations: list[str],
                       clip_start: float, caption_style: str
                       ) -> list[tuple[float, float, str]]:
    """Group-timed translated captions (karaoke timing does not survive
    translation); keyword emphasis stays on the longest word."""
    events = []
    for gi, group in enumerate(groups):
        if gi >= len(translations) or not group:
            break
        text = translations[gi].strip()
        if not text:
            continue
        tokens = text.split()
        ki = max(range(len(tokens)), key=lambda i: len(tokens[i]))
        colour = EMPHASIS_COLOURS[gi % len(EMPHASIS_COLOURS)]
        parts = []
        for i, tok in enumerate(tokens):
            tok = _escape(tok.upper() if caption_style == "hormozi" else tok)
            if i == ki and caption_style in ("hormozi", "minimal"):
                parts.append(f"{{\\c{colour}}}{tok}{{\\c&H00FFFFFF&}}")
            else:
                parts.append(tok)
        events.append((group[0].start - clip_start,
                       group[-1].end - clip_start, " ".join(parts)))
    return events


def _caption_events(words: list[Word], clip_start: float,
                    caption_style: str) -> list[tuple[float, float, str]]:
    """(start, end, ass_text) per display group, per style."""
    events = []
    if caption_style == "hormozi":
        # word-by-word snap in 1-2 word beats, ONE highlighted keyword,
        # pop-in scale — each beat replaces the previous
        for gi, group in enumerate(_groups(words, 2)):
            ki = _keyword_index(group)
            colour = EMPHASIS_COLOURS[gi % len(EMPHASIS_COLOURS)]
            parts = []
            for i, w in enumerate(group):
                token = _escape(w.word.upper())
                if i == ki:
                    parts.append(f"{{\\c{colour}}}{token}{{\\c&H00FFFFFF&}}")
                else:
                    parts.append(token)
            text = ("{\\fscx70\\fscy70\\t(0,60,\\fscx100\\fscy100)}"
                    + " ".join(parts))
            events.append((group[0].start - clip_start,
                           group[-1].end - clip_start, text))
    elif caption_style == "minimal":
        # dynamic minimalism: mixed case, keyword bolded + tinted, calm
        for group in _groups(words, 4):
            ki = _keyword_index(group)
            parts = []
            for i, w in enumerate(group):
                token = _escape(w.word)
                if i == ki:
                    parts.append(
                        f"{{\\b1\\c&H0000E5FF&}}{token}{{\\b0\\c&H00FFFFFF&}}")
                else:
                    parts.append(token)
            events.append((group[0].start - clip_start,
                           group[-1].end - clip_start, " ".join(parts)))
    else:  # karaoke
        for group in _groups(words, 3):
            parts = []
            for w in group:
                dur_cs = max(1, int((w.end - w.start) * 100))
                parts.append(f"{{\\kf{dur_cs}}}{_escape(w.word)}")
            events.append((group[0].start - clip_start,
                           group[-1].end - clip_start, " ".join(parts)))
    return events


def _caption_style_line(caption_style: str, align: int, margin: int) -> str:
    if caption_style == "hormozi":
        return (f"Style: Caption,Arial Black,116,&H00FFFFFF,&H00FFFFFF,"
                f"&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,9,3,"
                f"{align},60,60,{margin},1")
    if caption_style == "minimal":
        return (f"Style: Caption,Arial,78,&H00FFFFFF,&H00FFFFFF,"
                f"&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,5,2,"
                f"{align},70,70,{margin},1")
    # karaoke: yellow karaoke fill (Primary) over white (Secondary)
    return (f"Style: Caption,Arial,110,&H0000FFFF,&H00FFFFFF,"
            f"&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,8,2,"
            f"{align},60,60,{margin},1")


def _v2_style_line(cap: dict, align: int, low_margin: int) -> str:
    """Parameterized caption style (docs/15) — every preset param maps
    to an ASS style field."""
    margin = {"low": low_margin, "mid": 800, "high": 1250}.get(
        cap.get("position", "low"), low_margin)
    border = 4 if cap.get("back_box") else 1
    fill = (cap.get("fill") or "&H00FFFFFF&").strip("&") 
    outline_c = (cap.get("outline_color") or "&H00000000&").strip("&")
    back_c = (cap.get("back_color") or "&H80000000").strip("&")
    return (f"Style: Caption,{cap.get('font', 'Arial')},"
            f"{cap.get('size', 90)},&{fill},&H00FFFFFF,&{outline_c},"
            f"&{back_c},-1,0,0,0,100,100,0,0,{border},"
            f"{cap.get('outline', 5)},{cap.get('shadow', 2)},"
            f"{align},60,60,{margin},1")


def _v2_events(words: list[Word], clip_start: float,
               cap: dict) -> list[tuple[float, float, str]]:
    """Template-look caption events: grouping/uppercase/colour rotation/
    pop animation from the look's captions dict."""
    colours = cap.get("keyword_colors") or ["&H0000E5FF&"]
    fill = cap.get("fill") or "&H00FFFFFF&"
    pop = ("{\\fscx70\\fscy70\\t(0,60,\\fscx100\\fscy100)}"
           if cap.get("animation") == "pop" else "")
    karaoke = cap.get("animation") == "karaoke"
    events = []
    for gi, group in enumerate(_groups(words, int(cap.get("grouping", 3)))):
        ki = _keyword_index(group)
        colour = colours[gi % len(colours)]
        parts = []
        for i, w in enumerate(group):
            token = _escape(w.word.upper() if cap.get("uppercase")
                            else w.word)
            if karaoke:
                dur_cs = max(1, int((w.end - w.start) * 100))
                parts.append(f"{{\\kf{dur_cs}}}{token}")
            elif i == ki:
                parts.append(f"{{\\c{colour}}}{token}{{\\c{fill}}}")
            else:
                parts.append(token)
        events.append((group[0].start - clip_start,
                       group[-1].end - clip_start, pop + " ".join(parts)))
    return events


def build_ass(transcript: Transcript, clip_start: float, clip_end: float,
              hook: str, layout: str = "crop",
              caption_style: str = "hormozi",
              translations: "list[str] | None" = None,
              template_captions: "dict | None" = None,
              captions_off: bool = False) -> str:
    """ASS content for one clip; timestamps relative to the trimmed clip."""
    pos = LAYOUT_POS.get(layout, LAYOUT_POS["crop"])
    events: list[str] = []

    if hook:
        hook_end = (clip_end - clip_start if pos["hook_persists"]
                    else config.HOOK_OVERLAY_SEC)
        # animated entrance: fade + pop-in scale (docs/13)
        anim = "{\\fad(150,0)\\fscx70\\fscy70\\t(0,160,\\fscx100\\fscy100)}"
        events.append(
            f"Dialogue: 1,{_ts(0)},{_ts(hook_end)},Hook,,0,0,0,,"
            f"{anim}{_escape(hook.upper())}"
        )

    if captions_off:
        cap_events = []
    elif translations is not None:
        groups = caption_groups(transcript, clip_start, clip_end,
                                caption_style)
        cap_events = _translated_events(groups, translations, clip_start,
                                        caption_style)
    elif True:
        clip_words = [
            w for seg in transcript.segments for w in seg.words
            if w.start >= clip_start - 0.2 and w.end <= clip_end + 0.2
        ]
        if template_captions:
            cap_events = _v2_events(clip_words, clip_start,
                                    template_captions)
        else:
            cap_events = _caption_events(clip_words, clip_start,
                                         caption_style)
    for start, end, text in cap_events:
        events.append(
            f"Dialogue: 0,{_ts(start)},{_ts(end)},Caption,,0,0,0,,{text}")

    if template_captions:
        style_line = _v2_style_line(
            template_captions, pos["cap_align"], pos["cap_margin"])
    else:
        style_line = _caption_style_line(
            caption_style, pos["cap_align"], pos["cap_margin"])
    return (HEADER_TOP + style_line + "\n" + pos["hook"]
            + EVENTS_HEADER + "\n".join(events) + "\n")
