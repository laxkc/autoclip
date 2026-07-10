# 15 — Per-dimension preset system (Phase 13, supersedes docs/14 global looks)

User verdict on global templates: wrong abstraction. The professional
pattern (Submagic's ~40 named caption templates in categories; CapCut's
separate caption/effect/layout libraries) is **each dimension owns its
own preset gallery**:

| Dimension | Presets | Clip field |
|---|---|---|
| Captions | 12+ named caption templates | `caption_preset` |
| Color | grade presets (punchy, film-warm, B&W…) | `color_preset` |
| Layout | 4 framings (+ per-layout options) | `layout` |
| Motion | punch zooms, base zoom | `effects` |
| Audio | music moods | `effects.music` |
| SAM3 | spotlight, bg-blur, (trails gated) | `effects` |

## Files

`~/AutoClip/presets/captions.json` and `colors.json` — seeded from code
built-ins on first read, user file wins (brand kit). Caption preset
params feed the parameterized ASS engine (subtitles v2): font, size,
fill, uppercase, keyword_colors rotation, outline(+colour), shadow,
back_box(+colour), position, animation (pop|karaoke|none), grouping.
Color preset = {contrast, saturation, gamma, warmth} rendered as
eq+colorbalance ahead of every layout graph.

## Resolution order at render time

caption_preset → legacy clip.template captions → caption_style enum.
color_preset → legacy template grade → none. Legacy paths stay so old
clips render unchanged.

## Defaults

`presets.for_line(slug,label)` assigns caption_preset + color_preset +
effects per content line (code heuristic, no LLM call) so new clips
arrive styled.

## API / UI

GET /presets → {captions:{...}, colors:{...}}. Feedback accepts
caption_preset / color_preset. Style tab = one horizontally scrollable
visual preset row per section (simulated on the clip's own thumbnail);
the global TEMPLATES gallery is removed.

## Next (13b/13c, planned)

Revideo (MIT) overlay engine for browser-grade caption animation with
ASS fallback; SAM3 track data as engine props (pinned stickers,
follow-reframe; glow/color-pop/trails unlock with server masks).
