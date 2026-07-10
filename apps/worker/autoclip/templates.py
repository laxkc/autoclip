"""Template looks v2 (docs/14) — real editing templates.

A template is a LOOK: typography, colour grade, motion, music, effects.
Built-ins are seeded to ~/AutoClip/templates.json on first read so the
user can edit or add brand looks; the file wins over code.
"""

from __future__ import annotations

import json

from . import config

# ASS colours are &HBBGGRR&
YELLOW, GREEN, ORANGE = "&H0000E5FF&", "&H0005FF2C&", "&H000090FF&"
WHITE = "&H00FFFFFF&"

BUILTINS: dict[str, dict] = {
    "beast_mode": {
        "label": "Beast Mode",
        "layout": "crop",
        "captions": {"font": "Arial Black", "size": 122, "uppercase": True,
                     "keyword_colors": [YELLOW, GREEN], "outline": 9,
                     "shadow": 3, "back_box": False, "position": "low",
                     "animation": "pop", "grouping": 2},
        "grade": {"contrast": 1.12, "saturation": 1.3, "gamma": 1.0,
                  "warmth": 0},
        "motion": {"punch_zoom": True, "base_zoom": 0.08},
        "music": "upbeat",
        "effects": {},
        "progress": {"color": "0xFFC800", "height": 10},
    },
    "podcast_clean": {
        "label": "Podcast Clean",
        "layout": "stack",
        "captions": {"font": "Arial", "size": 96, "uppercase": False,
                     "keyword_colors": [YELLOW], "outline": 0, "shadow": 0,
                     "back_box": True, "position": "mid",
                     "animation": "none", "grouping": 3},
        "grade": {"contrast": 1.0, "saturation": 1.0, "gamma": 1.0,
                  "warmth": 0},
        "motion": {"punch_zoom": False, "base_zoom": 0.0},
        "music": "chill",
        "effects": {},
        "progress": {"color": "0xFFFFFF", "height": 8},
    },
    "film_look": {
        "label": "Film Look",
        "layout": "blur",
        "captions": {"font": "Georgia", "size": 78, "uppercase": False,
                     "keyword_colors": [YELLOW], "outline": 4, "shadow": 2,
                     "back_box": False, "position": "low",
                     "animation": "none", "grouping": 4},
        "grade": {"contrast": 1.08, "saturation": 0.92, "gamma": 0.97,
                  "warmth": 0.15},
        "motion": {"punch_zoom": False, "base_zoom": 0.04},
        "music": "emotional",
        "effects": {"bg_blur": True},
        "progress": {"color": "0xD9A05B", "height": 6},
    },
    "documentary": {
        "label": "Documentary",
        "layout": "headline",
        "captions": {"font": "Arial", "size": 72, "uppercase": False,
                     "keyword_colors": [ORANGE], "outline": 4, "shadow": 1,
                     "back_box": False, "position": "low",
                     "animation": "none", "grouping": 4},
        "grade": {"contrast": 1.04, "saturation": 0.85, "gamma": 1.0,
                  "warmth": 0.1},
        "motion": {"punch_zoom": False, "base_zoom": 0.05},
        "music": None,
        "effects": {"spotlight": True},
        "progress": {"color": "0xFFFFFF", "height": 6},
    },
    "viral_bold": {
        "label": "Viral Bold",
        "layout": "crop",
        "captions": {"font": "Arial Black", "size": 110, "uppercase": True,
                     "keyword_colors": [GREEN, YELLOW, ORANGE],
                     "outline": 8, "shadow": 3, "back_box": False,
                     "position": "mid", "animation": "pop", "grouping": 2},
        "grade": {"contrast": 1.1, "saturation": 1.2, "gamma": 1.0,
                  "warmth": -0.05},
        "motion": {"punch_zoom": True, "base_zoom": 0.06},
        "music": "tense",
        "effects": {},
        "progress": {"color": "0x2CFF05", "height": 10},
    },
    "bw_punch": {
        "label": "B&W Punch",
        "layout": "crop",
        "captions": {"font": "Arial Black", "size": 116, "uppercase": True,
                     "keyword_colors": [WHITE], "outline": 9, "shadow": 4,
                     "back_box": False, "position": "low",
                     "animation": "pop", "grouping": 2},
        "grade": {"contrast": 1.18, "saturation": 0.0, "gamma": 1.0,
                  "warmth": 0},
        "motion": {"punch_zoom": True, "base_zoom": 0.07},
        "music": "tense",
        "effects": {},
        "progress": {"color": "0xFFFFFF", "height": 10},
    },
    "bright_pop": {
        "label": "Bright Pop",
        "layout": "crop",
        "captions": {"font": "Arial", "size": 90, "uppercase": False,
                     "keyword_colors": [ORANGE], "outline": 5, "shadow": 2,
                     "back_box": False, "position": "low",
                     "animation": "pop", "grouping": 3},
        "grade": {"contrast": 1.05, "saturation": 1.22, "gamma": 1.06,
                  "warmth": 0.08},
        "motion": {"punch_zoom": False, "base_zoom": 0.05},
        "music": "chill",
        "effects": {},
        "progress": {"color": "0xFF9000", "height": 8},
    },
    "clean": {
        "label": "Clean",
        "layout": "crop",
        "captions": {"font": "Arial", "size": 78, "uppercase": False,
                     "keyword_colors": [YELLOW], "outline": 5, "shadow": 2,
                     "back_box": False, "position": "low",
                     "animation": "none", "grouping": 4},
        "grade": {"contrast": 1.0, "saturation": 1.0, "gamma": 1.0,
                  "warmth": 0},
        "motion": {"punch_zoom": False, "base_zoom": 0.06},
        "music": None,
        "effects": {},
        "progress": {"color": "0xFFC800", "height": 10},
    },
}

TEMPLATES_PATH = config.AUTOCLIP_HOME / "templates.json"


def load() -> dict[str, dict]:
    """User file wins; seeded (and re-seeded when the file predates v2 —
    v2 entries have a `captions` dict) on read."""
    if TEMPLATES_PATH.exists():
        try:
            data = json.loads(TEMPLATES_PATH.read_text())
            if any("captions" in t for t in data.values()):
                return data
        except Exception:
            pass
    TEMPLATES_PATH.parent.mkdir(parents=True, exist_ok=True)
    TEMPLATES_PATH.write_text(json.dumps(BUILTINS, indent=2))
    return dict(BUILTINS)


def for_line(slug: str, label: str) -> str:
    """Starting look for a clip from its content line's character."""
    text = f"{slug} {label}".lower()
    if any(w in text for w in ("action", "funny", "chaos", "fail",
                               "peril", "danger", "goal", "clutch")):
        return "viral_bold"
    if any(w in text for w in ("emotional", "cute", "heart", "bond",
                               "quiet", "story")):
        return "film_look"
    if any(w in text for w in ("interview", "talk", "podcast", "debate",
                               "conversation", "founder", "expert")):
        return "beast_mode"
    if any(w in text for w in ("nature", "wild", "documentary", "history")):
        return "documentary"
    return "clean"


def resolve(name: str) -> "dict | None":
    """Full look parameters for the render engine, or None."""
    return load().get(name)


def apply(name: str) -> "dict | None":
    """The clip-field bundle a template tap sets (the rest of the look is
    resolved at render time from the template name)."""
    t = resolve(name)
    if not t:
        return None
    effects = dict(t.get("effects") or {})
    if t.get("music"):
        effects["music"] = t["music"]
    if (t.get("motion") or {}).get("punch_zoom"):
        effects["punch_zoom"] = True
    return {"layout": t.get("layout", "crop"),
            "caption_style": "hormozi", "effects": effects}
