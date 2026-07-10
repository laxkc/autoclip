# 12 — UI Design System (Phase 9)

Reference anatomy from the tools creators already trust: Opus Clip pairs
every clip with a **virality-score ring** and organizes editing into
labeled caption/layout/template sections; CapCut and Canva converge on
**player + labeled properties panel + timeline**. Our review page had the
right bones (triage queue + sticky panel) but the panel was an unlabeled
vertical stack, trim was raw number inputs, icons were emoji, and the
9:16 preview had no visible frame.

## The properties panel (right side of the review page)

```text
╭──────────────╮   device-frame canvas: rounded bezel, clipped bounds —
│  9:16 canvas │   every layout (crop/blur/headline/stack) previews
╰──────────────╯   inside a visible phone frame
▶ ●───○─────────   scrubber: draggable playhead + in/out TRIM HANDLES
 [in]      [out]   that snap to word boundaries (CapCut micro-timeline)
┌─────┬─────┬────┐
│Edit │Style│Info│  labeled tabs (Opus pattern), Edit is default
└─────┴─────┴────┘
 Edit : hook + regenerate, caption, precise trim numbers
 Style: LAYOUT picker + CAPTIONS picker, labeled, visual chips
 Info : score ring + breakdown bars, AI reason, status, rendered-as
[Approve & render] [Reject] [⋯]   ← actions pinned OUTSIDE the tabs
```

Rules:
- Decisions (approve/reject/download/delete) are never inside a tab —
  always visible under the panel.
- The trim handles snap to whisper word boundaries on release; the exact
  numbers stay available in the Edit tab.
- The scrubber domain extends ±8s beyond the clip so handles can grow
  the window, clamped to the video.

## Icons & score

- `lucide-react` everywhere; **no emoji as controls** (emoji allowed in
  content, e.g. captions users type).
- `ScoreRing`: SVG circular progress with the number inside; colour bands
  green ≥8, amber ≥6.5, neutral below. Used on clip rows and Info tab.

## Brand defaults (settings)

Gear popover in the nav → persisted server-side in
`~/AutoClip/settings.json` via `GET/PATCH /settings`:
- `caption_style_default` (hormozi | karaoke | minimal)
- `motion_zoom` (bool) — render-time
- `progress_bar` (bool) — render-time
Render reads settings.json at render time (env vars remain as overrides).
Set the channel's look once instead of per clip.

## Editor workspace (Phase 13 redesign)

The video page is a three-pane editor (CapCut-desktop / Descript
pattern), because the job is EDITING one clip at a time, not browsing
a list:

```
[strip 280px]  [        stage (flex)        ]  [inspector 330px]
 thumb+hook     device-frame canvas 340px       Edit/Style/Info tabs
 score ring     scrubber + keyboard hint        pinned actions
 slim cat h3
 (scrolls)      (sticky)                        (sticky)
```

- The strip is thumbnail-first: 9:16 thumb, 2-line hook, 24px score
  ring; approve/reject appear on hover. Category headers are slim
  chips with count/quota + mine-more + zip.
- Profile panel + interest heatmap sit full-width ABOVE the workspace.
- The canvas is the biggest element on screen — the thing being edited.
- E2E contract preserved: [data-clip-row], section h3, hook input
  label, Save edits / Approve & render / Download MP4 / Delete.

## Style tab control anatomy (Phase 10 polish)

No native form controls in the properties panel — native `<select>` /
`<input type=checkbox>` read as "unstyled webpage", not a pro tool.
Every Style control is one of three shapes:

- **Pill group** — mutually exclusive choice (layout, caption style,
  music mood, caption language). Selected pill: amber border + tint.
  Language pills are uppercase codes with the full language as tooltip.
- **Switch** — boolean (punch zooms, mask effects). Custom `role=switch`
  track/knob, amber when on; disabled = 40% opacity + not-allowed cursor.
- **Section kicker** — every section header is icon + uppercase label
  (lucide, 12px): Layout, Type, Music2, Zap, Languages, Lock.

Gated features (SAM 3 mask effects) live in a bordered sub-card with a
Lock kicker and one plain-language line about what unlocks them — they
advertise the roadmap instead of looking broken. Helper notes (e.g. the
music drop-folder) are single 10px lines under their own section, not
global footnotes. The "rendered as X" fallback warning shows only while
the selected layout is the one that fell back (a stale warning about a
layout the user already left is noise).

## Consistency tokens

- Radius: `rounded-md` controls, `rounded-xl` cards/panels, bezel `2rem`.
- One accent (amber-500) for primary actions/selection; emerald=approve,
  red=destructive only.
- Breadcrumb header on detail pages (`Library / <video title>`).
- Focus-visible rings on all interactive elements.
