"""Per-dimension presets (docs/15) — captions and color grades.

Each dimension owns its gallery (the Submagic/CapCut pattern). Built-ins
seed ~/AutoClip/presets/*.json on first read; the user file wins.
"""

from __future__ import annotations

import json

from . import config

# ASS colours are &HBBGGRR&
YELLOW, GREEN, ORANGE = "&H0000E5FF&", "&H0005FF2C&", "&H000090FF&"
CYAN, MAGENTA, WHITE = "&H00FFF01E&", "&H00FF00DC&", "&H00FFFFFF&"
RED = "&H002020FF&"

CAPTIONS: dict[str, dict] = {
    "hormozi": {"label": "Hormozi", "font": "Arial Black", "size": 116,
                "uppercase": True, "keyword_colors": [YELLOW, GREEN, ORANGE],
                "outline": 9, "shadow": 3, "position": "low",
                "animation": "pop", "grouping": 2},
    "beast": {"label": "Beast", "font": "Arial Black", "size": 126,
              "uppercase": True, "keyword_colors": [YELLOW],
              "outline": 10, "shadow": 4, "position": "mid",
              "animation": "pop", "grouping": 1},
    "karaoke_fill": {"label": "Karaoke Fill", "font": "Arial", "size": 108,
                     "fill": "&H0000FFFF&", "keyword_colors": [WHITE],
                     "outline": 8, "shadow": 2, "position": "low",
                     "animation": "karaoke", "grouping": 3},
    "boxed_podcast": {"label": "Boxed Podcast", "font": "Arial", "size": 92,
                      "keyword_colors": [YELLOW], "outline": 0, "shadow": 0,
                      "back_box": True, "back_color": "&H90000000",
                      "position": "mid", "animation": "none", "grouping": 3},
    "yellow_bar": {"label": "Yellow Bar", "font": "Arial Black", "size": 88,
                   "fill": "&H00000000&", "keyword_colors": ["&H00000000&"],
                   "back_box": True, "back_color": "&H0000E5FF",
                   "outline": 0, "shadow": 0, "position": "low",
                   "animation": "none", "grouping": 3},
    "neon": {"label": "Neon", "font": "Arial Black", "size": 104,
             "uppercase": True, "fill": CYAN, "keyword_colors": [MAGENTA],
             "outline": 2, "outline_color": "&H00802060",
             "shadow": 6, "position": "low", "animation": "pop",
             "grouping": 2},
    "serif_film": {"label": "Serif Film", "font": "Georgia", "size": 80,
                   "keyword_colors": [YELLOW], "outline": 4, "shadow": 2,
                   "position": "low", "animation": "none", "grouping": 4},
    "uppercase_stroke": {"label": "Stroke", "font": "Arial Black",
                         "size": 110, "uppercase": True,
                         "keyword_colors": [WHITE], "outline": 11,
                         "shadow": 0, "position": "low",
                         "animation": "none", "grouping": 2},
    "soft_shadow": {"label": "Soft Shadow", "font": "Arial", "size": 96,
                    "keyword_colors": [ORANGE], "outline": 0, "shadow": 8,
                    "position": "low", "animation": "pop", "grouping": 3},
    "red_alert": {"label": "Red Alert", "font": "Arial Black", "size": 112,
                  "uppercase": True, "keyword_colors": [RED],
                  "outline": 9, "shadow": 3, "position": "mid",
                  "animation": "pop", "grouping": 2},
    "minimal": {"label": "Minimal", "font": "Arial", "size": 76,
                "keyword_colors": [YELLOW], "outline": 4, "shadow": 2,
                "position": "low", "animation": "none", "grouping": 4},
    "green_money": {"label": "Money", "font": "Arial Black", "size": 114,
                    "uppercase": True, "keyword_colors": [GREEN],
                    "outline": 9, "shadow": 3, "position": "low",
                    "animation": "pop", "grouping": 2},
}

MOTIONS: dict[str, dict] = {
    "static": {"label": "Static", "base_zoom": 0.0, "punch": False,
               "pulse": 0.0, "shake": 0},
    "slow_push": {"label": "Slow Push", "base_zoom": 0.07,
                  "punch": False, "pulse": 0.0, "shake": 0},
    "punch_in": {"label": "Punch-In", "base_zoom": 0.05, "punch": True,
                 "pulse": 0.0, "shake": 0},
    "handheld": {"label": "Handheld", "base_zoom": 0.05, "punch": False,
                 "pulse": 0.0, "shake": 7},
    "pulse": {"label": "Beat Pulse", "base_zoom": 0.04, "punch": False,
              "pulse": 0.035, "shake": 0},
    "hype": {"label": "Hype", "base_zoom": 0.06, "punch": True,
             "pulse": 0.03, "shake": 5},
}

COLORS: dict[str, dict] = {
    "none": {"label": "Original", "contrast": 1.0, "saturation": 1.0,
             "gamma": 1.0, "warmth": 0},
    "punchy": {"label": "Punchy", "contrast": 1.12, "saturation": 1.3,
               "gamma": 1.0, "warmth": 0},
    "film_warm": {"label": "Film Warm", "contrast": 1.08,
                  "saturation": 0.92, "gamma": 0.97, "warmth": 0.15},
    "bw": {"label": "B&W", "contrast": 1.18, "saturation": 0.0,
           "gamma": 1.0, "warmth": 0},
    "bright": {"label": "Bright", "contrast": 1.05, "saturation": 1.22,
               "gamma": 1.06, "warmth": 0.08},
    "moody_teal": {"label": "Moody Teal", "contrast": 1.1,
                   "saturation": 1.05, "gamma": 0.95, "warmth": -0.12},
    "vintage": {"label": "Vintage", "contrast": 0.95, "saturation": 0.8,
                "gamma": 1.05, "warmth": 0.2},
    "teal_orange": {"label": "Teal-Orange", "contrast": 1.1,
                    "saturation": 1.15, "gamma": 1.0, "warmth": 0,
                    "sh_cool": 0.16, "hi_warm": 0.1},
    "golden_hour": {"label": "Golden Hour", "contrast": 0.97,
                    "saturation": 1.1, "gamma": 1.04, "warmth": 0.22,
                    "brightness": 0.02},
    "faded": {"label": "Faded", "contrast": 0.88, "saturation": 0.82,
              "gamma": 1.08, "warmth": 0.05, "grain": 8},
    "noir": {"label": "Noir", "contrast": 1.25, "saturation": 0.0,
             "gamma": 0.98, "warmth": 0, "vignette": True, "grain": 6},
    "cinema_dark": {"label": "Cinema Dark", "contrast": 1.12,
                    "saturation": 0.95, "gamma": 0.92, "warmth": -0.06,
                    "sh_cool": 0.1, "vignette": True},
}

# voice-polish chains (docs/15): applied to the speech track before the
# music duck; every chain ends in broadcast loudness
AUDIO: dict[str, dict] = {
    "clean": {"label": "Clean", "chain": "afftdn=nr=12"},
    "podcast_pro": {"label": "Podcast Pro",
                    "chain": "highpass=f=90,afftdn=nr=12,"
                             "acompressor=threshold=-18dB:ratio=3:attack=15:release=180,"
                             "equalizer=f=3200:t=q:w=1.4:g=2.5"},
    "deep": {"label": "Deep Voice",
             "chain": "afftdn=nr=10,equalizer=f=110:t=q:w=1.2:g=4,"
                      "acompressor=threshold=-16dB:ratio=3"},
    "bright": {"label": "Crisp",
               "chain": "afftdn=nr=12,equalizer=f=7800:t=q:w=1.5:g=3,"
                        "deesser"},
    "radio": {"label": "Radio",
              "chain": "highpass=f=280,lowpass=f=3600,"
                       "acompressor=threshold=-20dB:ratio=6:attack=5:release=120"},
    "raw": {"label": "Raw", "chain": "anull"},
}

# ElevenLabs-style voice characters (docs/15): en swaps real neural
# voices; ne/hi have ONE male voice so characters are prosody+EQ shaped
VOICE_STYLES: dict[str, dict] = {
    "default": {"label": "Default", "rate": "+0%", "pitch": "+0Hz",
                "post": "", "en_voice": None},
    "narrator": {"label": "Narrator", "rate": "-8%", "pitch": "-12Hz",
                 "post": "equalizer=f=140:t=q:w=1.2:g=3",
                 "en_voice": "en-US-ChristopherNeural"},
    "energetic": {"label": "Energetic", "rate": "+18%", "pitch": "+5Hz",
                  "post": "", "en_voice": "en-US-GuyNeural"},
    "casual": {"label": "Casual", "rate": "+3%", "pitch": "+0Hz",
               "post": "", "en_voice": "en-US-BrianNeural"},
    "deep_movie": {"label": "Deep Movie", "rate": "-5%", "pitch": "-20Hz",
                   "post": "equalizer=f=110:t=q:w=1.1:g=5,"
                           "acompressor=threshold=-16dB:ratio=3",
                   "en_voice": "en-US-AndrewNeural"},
    "calm": {"label": "Calm", "rate": "-12%", "pitch": "-5Hz",
             "post": "", "en_voice": "en-US-SteffanNeural"},
}

PRESETS_DIR = config.AUTOCLIP_HOME / "presets"


def _load(name: str, builtins: dict) -> dict[str, dict]:
    """User file wins per key; NEW built-ins merge in (and persist) so
    shipping more presets reaches existing installs."""
    path = PRESETS_DIR / f"{name}.json"
    merged = dict(builtins)
    if path.exists():
        try:
            merged.update(json.loads(path.read_text()))
        except Exception:
            pass
    PRESETS_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(merged, indent=2))
    return merged


def captions() -> dict[str, dict]:
    return _load("captions", CAPTIONS)


def colors() -> dict[str, dict]:
    return _load("colors", COLORS)


def motions() -> dict[str, dict]:
    return _load("motions", MOTIONS)


def audio() -> dict[str, dict]:
    return _load("audio", AUDIO)


def voice_styles() -> dict[str, dict]:
    return _load("voices", VOICE_STYLES)


def for_line(slug: str, label: str) -> dict:
    """Per-dimension defaults for a new clip from its content line —
    code heuristic, no LLM call."""
    text = f"{slug} {label}".lower()
    if any(w in text for w in ("action", "funny", "chaos", "fail",
                               "peril", "danger", "goal", "clutch")):
        return {"caption_preset": "beast", "color_preset": "punchy",
                "effects": {"music": "tense", "punch_zoom": True}}
    if any(w in text for w in ("emotional", "cute", "heart", "bond",
                               "quiet", "story")):
        return {"caption_preset": "serif_film", "color_preset": "film_warm",
                "effects": {"music": "emotional"}}
    if any(w in text for w in ("interview", "talk", "podcast", "debate",
                               "conversation", "founder", "expert",
                               "insight", "lesson")):
        return {"caption_preset": "hormozi", "color_preset": "punchy",
                "effects": {"music": "upbeat", "punch_zoom": True}}
    if any(w in text for w in ("nature", "wild", "documentary", "history")):
        return {"caption_preset": "minimal", "color_preset": "film_warm",
                "effects": {}}
    return {"caption_preset": "minimal", "color_preset": "none",
            "effects": {}}
