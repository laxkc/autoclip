# 14 — Template Looks v2 (real editing templates)

Phase 12a shipped templates as bundles of existing toggles — user
verdict: "average, no real use cases". Real templates (CapCut packs,
Submagic themes) are distinct VISUAL LOOKS. v2 makes the template file
carry actual style parameters that the render engine consumes.

## Schema (~/AutoClip/templates.json, file wins over code)

```json
{
  "beast_mode": {
    "label": "Beast Mode",
    "layout": "crop",
    "captions": {
      "font": "Arial Black", "size": 122, "uppercase": true,
      "keyword_colors": ["&H0000E5FF&", "&H0005FF2C&"],
      "outline": 9, "shadow": 3, "back_box": false,
      "position": "low", "animation": "pop", "grouping": 2
    },
    "grade": {"contrast": 1.12, "saturation": 1.3, "gamma": 1.0,
              "warmth": 0},
    "motion": {"punch_zoom": true, "base_zoom": 0.08},
    "music": "upbeat",
    "effects": {},
    "progress": {"color": "0xFFC800", "height": 10}
  }
}
```

- `captions` parameterizes the ASS engine (subtitles.build_ass): font,
  size, uppercase, keyword colour rotation, outline/shadow, optional
  black back-box, position (low|mid|high maps to layout-safe MarginV),
  animation (pop|none|karaoke), words-per-group.
- `grade` renders as `eq=contrast:saturation:gamma` +
  `colortemperature` (warmth ±) ahead of the layout graph — every
  template is visibly different footage, not just different text.
- `motion.base_zoom` overrides the subtle default zoom; punch_zoom as
  before.
- `progress` themes the progress bar per template.
- Legacy keys (caption_style enum) still work — "custom" clips keep the
  old path.

## The 8 built-in looks

| slug | modeled on | signature |
|---|---|---|
| beast_mode | MrBeast clips | huge pop captions, sat+1.3, punches |
| podcast_clean | clip-show pods | stack, boxed white captions, neutral |
| film_look | A24/teal-orange | blur layout, minimal low captions, warm shadows, emotional bed, bg_blur |
| documentary | Nat Geo | headline, small captions, slight desat + warm, spotlight |
| viral_bold | Submagic | word-pop, green/yellow rotation, tense bed |
| bw_punch | fashion edits | saturation 0, white bold, punches |
| bright_pop | lifestyle | brightness/sat up, chill bed, minimal captions |
| clean | default | no grade, minimal captions, nothing else |

## UI

Gallery cards simulate the look with CSS: `filter:
contrast()/saturate()/sepia()/grayscale()` from `grade`, caption chip in
the template's own font-weight/colors. Device-frame preview applies the
same CSS filter live when a template is active.

## Render integration

`render._render_segment` resolves clip.template → params once:
grade filter prepended to the layout graph; captions dict passed to
build_ass; progress bar themed; base_zoom applied. Resolution happens at
render time so editing templates.json restyles future renders without
touching clips.
