"""Style templates (docs/07 Phase 12a) — one named look per tap.

A template bundles layout + caption style + music + effects. Built-ins
are seeded to ~/AutoClip/templates.json on first read so the user can
edit them or add brand templates; the file wins over code.
"""

from __future__ import annotations

import json

from . import config

BUILTINS: dict[str, dict] = {
    "hormozi": {"label": "Hormozi", "layout": "crop",
                "caption_style": "hormozi",
                "effects": {"music": "upbeat", "punch_zoom": True}},
    "podcast": {"label": "Podcast", "layout": "stack",
                "caption_style": "karaoke",
                "effects": {"music": "chill"}},
    "cinematic": {"label": "Cinematic", "layout": "blur",
                  "caption_style": "minimal",
                  "effects": {"music": "emotional", "bg_blur": True}},
    "spotlight_doc": {"label": "Spotlight doc", "layout": "crop",
                      "caption_style": "minimal",
                      "effects": {"spotlight": True}},
    "chaos": {"label": "Chaos", "layout": "crop",
              "caption_style": "hormozi",
              "effects": {"music": "tense", "punch_zoom": True,
                          "bg_blur": True}},
    "clean": {"label": "Clean", "layout": "crop",
              "caption_style": "minimal", "effects": {}},
}

TEMPLATES_PATH = config.AUTOCLIP_HOME / "templates.json"


def load() -> dict[str, dict]:
    """User file wins; seeded with built-ins on first read."""
    if not TEMPLATES_PATH.exists():
        TEMPLATES_PATH.parent.mkdir(parents=True, exist_ok=True)
        TEMPLATES_PATH.write_text(json.dumps(BUILTINS, indent=2))
        return dict(BUILTINS)
    try:
        return json.loads(TEMPLATES_PATH.read_text())
    except Exception:
        return dict(BUILTINS)


def for_line(slug: str, label: str) -> str:
    """Starting template for a clip, from its content line's character —
    same vocabulary as worker.default_effects, no LLM call."""
    text = f"{slug} {label}".lower()
    if any(w in text for w in ("action", "funny", "chaos", "fail",
                               "peril", "danger", "goal", "clutch")):
        return "chaos"
    if any(w in text for w in ("emotional", "cute", "heart", "bond",
                               "quiet", "story")):
        return "cinematic"
    if any(w in text for w in ("interview", "talk", "podcast", "debate",
                               "conversation", "founder", "expert")):
        return "hormozi"
    return "clean"


def apply(name: str) -> "dict | None":
    """The clip-field bundle a template sets, or None if unknown."""
    t = load().get(name)
    if not t:
        return None
    return {"layout": t.get("layout", "crop"),
            "caption_style": t.get("caption_style", "hormozi"),
            "effects": dict(t.get("effects") or {})}
