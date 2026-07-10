# 13 — Effects & Audio Suite (Phase 10 design)

Post-clip professional finishing. Research-grounded: the pro clip tools
(Opus, Submagic, Vizard) all bundle **music with smart ducking, sound
timed to captions, and B-roll**; Meta's SAM 3 Playground showcases the
mask effects audiences already recognize (desaturate background, blur,
motion trails).

## Per-clip `effects` (clips.effects JSON)

```json
{
  "music": "off | chill | upbeat | tense | emotional",
  "punch_zoom": true,
  "caption_lang": null,
  "spotlight": false,
  "bg_blur": false,
  "trails": false
}
```

Defaults are a CODE heuristic from the clip's content line (no LLM call):
action/funny → punch_zoom; emotional/cute → music mood; everything else
conservative. User overrides in the Style tab; all effects independently
skippable — a missing ingredient (no music files, no masks) can never
fail a render.

## Pillar A — Audio & motion (shipped)

- **Music bed + smart ducking**: user drops royalty-free files in
  `~/AutoClip/music/{chill,upbeat,tense,emotional}/`; deterministic pick
  per clip; `sidechaincompress` ducks music under speech; `amix` +
  limiter. Music files are user-supplied only — never downloaded.
- **Punch-zooms**: at `audio_spike > 0.6` moments inside the clip (max 4,
  ≥2s apart), an abrupt 1.13x punch for ~0.35s — implemented as a
  time-expression crop+scale (crop supports `t`), stacked on the subtle
  base zoom. Crop layout only.
- **Denoise**: `afftdn` ahead of loudnorm.
- **Animated hook**: pop-in scale + fade via ASS `\t`/`\fad`.

## Pillar B — SAM 3 subject effects (box-driven, shipped 2026-07-10)

Re-probed: the service still returns boxes only (`masks: true` accepted,
no mask field). **Spotlight and background-blur ship anyway**, driven by
tracked boxes: `sam3.subject_boxes` picks the strongest instance
(frames x mean area, prompts from the profile's visual_subjects), render
writes an 8fps grayscale PNG sequence — a feathered ellipse (1.5x padded
axes, soft band) lerped between tracked boxes — and composites
`split -> boxblur/lutyuv(y*0.45) bg -> alphamerge -> overlay` ahead of
the layout graph. Degrades to a no-op when the tunnel is down or nothing
tracks. Motion trails stay gated on true pixel masks (spec in docs/10);
when masks land, the PNG sequence just switches from ellipses to RLE
decodes — the compositing pipeline is already in place.

## Pillar C — Translated captions (shipped)

`caption_lang` → Claude batch-translates the caption groups (cached in
`translations.json` per clip window + lang); rendered group-timed (word
karaoke timing does not survive translation; hormozi/minimal styles keep
keyword emphasis on the longest word).

## Pillar D — Compilation transitions (shipped)

Plan renders combine beats with `xfade` (0.25s) + `acrossfade` instead of
hard-cut concat. Configurable off via settings later if wanted.

## Out of scope (recorded)

TTS dubbing (needs quality local TTS + lip-sync questions), AI B-roll
generation, sound-effect packs.
