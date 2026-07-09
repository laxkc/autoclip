# 08 — Dynamic Categories (Phase 6 design)

**Problem:** categories and their rubrics were hardcoded (and animal-flavored),
capping the product at one niche. The system must work for ANY video —
podcasts, gaming, tutorials, vlogs, sports, documentaries.

**Solution:** two AI passes. First *understand* the video, then score against
categories the AI invented for that specific video.

```text
transcript + signals ready
        ↓
PASS 1 — profile (new stage, cached video_profile.json)
  input:  title, evenly-sampled transcript excerpt, duration,
          signal character (speech/motion/audio stats), subject detections,
          optional user focus hint ("emphasize funny moments")
  output: video_kind, audience, tone, summary,
          3-6 INVENTED categories {slug, label, description, engagement},
          signal_emphasis {signal → 0..1}
        ↓
candidates (stage 6) — weights from profile.signal_emphasis
        ↓
PASS 2 — scoring (stage 7) — rubric block IS the profile's categories;
  each verdict gets clip_type = category slug (+ label persisted on the clip)
        ↓
select top 3 per category → separate content lines per category
```

## Rules

- The profiling prompt reasons from the VIEWER's perspective: what makes
  someone stop scrolling, does the moment work sound-off, does it stand
  alone without context. Categories are engaging content lines
  ("Wait-for-it moments", "Hot takes"), not taxonomy ("segment 1").
- No niche vocabulary in code or prompts — examples in the prompt only
  illustrate the output style.
- Claude-unreachable fallback: a generic profile (Highlights / Funny /
  Informative) so the pipeline never dies.
- Legacy presets (funny/emotional/…) still work and skip the profile pass;
  the UI no longer offers them — it sends preset=auto + optional focus hint.
- Categories are per-video; the Exports page groups across videos by LABEL
  text, so same-labeled lines merge into one shelf.

## Touch points

| Layer | Change |
|---|---|
| schemas | `ClipCategory`, `VideoProfile`; `ClipVerdict.clip_label` |
| adapter | `profile_video()` (cached, fallback); scoring takes profile |
| pipeline | `profile` stage between signals & candidates; STAGE_PCT update |
| candidates | weights built from signal_emphasis (balanced base) |
| db | `clips.category_label` column (in-place ALTER migration) |
| api | `GET /videos/{id}/profile`; upload/youtube accept `focus_hint` |
| web | palette-by-slug colors (categories.ts), "What the AI understood" panel, exports group by label, focus-hint input replaces preset grid |

## video_profile.json schema

```json
{
  "video_kind": "nature documentary",
  "audience": "animal lovers, families",
  "tone": "warm, narrated, high-stakes moments",
  "summary": "one short paragraph",
  "categories": [
    {
      "slug": "wait-for-it",
      "label": "Wait-for-it moments",
      "description": "slow build with a visible payoff inside the window",
      "engagement": "viewers stay to see the payoff; strong for retention"
    }
  ],
  "signal_emphasis": {"motion": 0.8, "audio_spike": 0.7, "speech_density": 0.3}
}
```
