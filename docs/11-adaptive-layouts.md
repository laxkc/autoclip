# 11 — Adaptive Layouts (Phase 8 design)

**Problem:** a hard 9:16 center/tracked crop keeps ~32% of a 16:9 frame.
For wide multi-subject content (sports, group scenes, two-person
interviews) the crop discards the content that makes the moment work —
the ball leaves the frame, the second speaker disappears. Top creators
don't use one framing; they pick a **layout per clip**.

## The four layouts

| layout | frame | text placement | best for |
|---|---|---|---|
| `crop` | full-bleed 9:16, subject-tracked (SAM3 > YOLO > center) | hook card 2.5s top, karaoke captions lower third | ONE subject carries the moment: wildlife close-ups, single talking head |
| `blur` | full source frame centered; blurred, darkened blow-up fills top/bottom | hook in top blur band, captions in bottom band | wide action where the whole frame matters: sports plays, herds, landscapes |
| `headline` | dark panel; big persistent hook text on top; full source frame below; captions under it | headline = the hook, full clip duration, large type | speech-carried moments: interviews, lectures, commentary |
| `stack` | two subject-centered crops stacked 1080×960 each | captions centered at the seam | two-person conversations (podcast style) |

```text
   crop          blur          headline        stack
┌─────────┐  ┌─────────┐  ┌─────────────┐  ┌─────────┐
│         │  │▒▒▒hook▒▒│  │  WHY        │  │ speaker │
│   🦆    │  │─────────│  │  AIRLINES   │  │   A     │
│ subject │  │  full   │  │  ARE BROKE  │  ├─────────┤
│  fills  │  │  16:9   │  │─────────────│  │ speaker │
│  frame  │  │─────────│  │  full 16:9  │  │   B     │
│         │  │▒captions│  │─ captions ──│  │         │
└─────────┘  └─────────┘  └─────────────┘  └─────────┘
```

## Selection: AI per clip, user override

- Scoring (docs/08) returns `layout` per verdict with this guidance:
  single tracked subject → `crop`; wide multi-subject action → `blur`;
  the words are the hook → `headline`; exactly two people talking to
  each other → `stack`. Default `crop` on anything invalid.
- The clip detail panel has a 4-way layout switch; the 9:16 preview
  simulates the chosen layout live (stack shows a schematic — its crops
  are computed at render time). Changing layout records an `edited`
  feedback row (tuning data) and re-render applies it.
- Compilations/series render each beat with its clip's layout.

## Safe zones

Text must avoid platform UI: keep hooks below the top ~8% and captions
above the bottom ~17% (TikTok/Reels/Shorts overlay bands). Encoded in the
ASS styles per layout, not left to chance.

## Render implementation (all in `_render_segment(layout=...)`)

- `crop` — existing: cover-scale (lanczos) → crop at subject cx → ass.
- `blur` — `split` → bg: cover-scale, crop, `gblur sigma≈25`, darken →
  fg: fit-width scale → overlay centered → ass.
- `headline` — fg fit-width → `pad` to 1080×1920 on near-black, video
  centered at ~45% height → ass with `headline=True`: Hook style becomes
  large (≈96px), persists the WHOLE clip, wraps in the top panel;
  captions placed just under the video.
- `stack` — two person regions from a one-shot YOLO pass on the window's
  midpoint frame (two largest `person` boxes; SAM3 track cache used when
  present). Each half: crop a 9:8 region around the speaker → scale
  1080×960 → `vstack` → ass. **Fallback:** fewer than two people found →
  render as `blur` (never fail the render).

Vertical/square sources: `crop` behaves as today (cover), `blur`/`headline`
still work (fit-width). Nothing about non-16:9 inputs breaks.

## Data & API

- `ClipVerdict.layout` (validated, default `crop`) → `clips.layout`
  column (additive SQLite migration) → render job + `render_settings`.
- `POST /clips/{id}/feedback` `edited` accepts `layout`.
- Sidecar JSON records the layout used.

## Acceptance

One clip per layout rendered from real library footage and frame-checked:
football → `blur` (full pitch visible), lecture → `headline` (persistent
title card), duckling → `crop` (unchanged), interview window → `stack`
(or graceful blur fallback when <2 people). E2E stays green.
