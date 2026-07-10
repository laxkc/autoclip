# 09 — Content Production Brain (Phase 7 design)

**Problem:** the pipeline thinks like a viewer (find global interest peaks,
label them) so categories come out thin — one danger clip, one cute clip.
An editor thinks like a publisher: each category is a **content line** that
must be FILLED so real content (compilations, series, batches of posts) can
be made from it.

**Research grounding** (deep-research run 2026-07-09, adversarially verified):
- Content pillars: creators run **3–5 pillars**; every post maps to one
  (Sprout Social, Metricool, Opus Clip strategy guide).
- Yield: Riverside Magic Clips docs: **~2 clips per 5 minutes** of source,
  30–90s each; Opus: a 30-min podcast → 10–15 clips.
- Theme-targeted extraction is a real workflow (Riverside keyword-driven
  clips) — discovery driven by the theme, not one global pass.
- Opus Clip outputs a flat Virality-ranked list, **not** thematic groups —
  per-line organization is differentiation.
- Series/recurring formats: **2–3× more saves+shares** than standalones;
  pros batch-produce and schedule 3–4 weeks ahead.

## Phase 7a — Yield quotas + per-category mining  ◀ implement first

```text
profile (docs/08) →
  quotas computed in CODE (not by the LLM):
    total_target = clamp(duration_sec / 150, 6, 30)   # 2 clips / 5 min
    per line: quota = max(LINE_MIN_CLIPS=3, total_target / n_categories)
    stored on each ClipCategory.quota in video_profile.json
        ↓
  candidate discovery becomes a UNION of:
    a) signal mining (existing): interest-curve peaks
    b) SEMANTIC MINING (new): one batched Claude call reads the full
       timestamped transcript + the category definitions and nominates
       windows PER LINE ("every danger moment"), cached mined_moments.json
  nominations merge with signal windows (dedupe >50% overlap, semantic tag
  wins), snap to scenes/sentences, clamp 15–60s, tagged suggested_category
        ↓
  scoring sees the suggested line as a hint (Claude still decides final)
        ↓
  selection: top clips PER LINE up to its quota (score ≥ AUTO_MIN_SCORE)
```

No-speech videos: semantic mining yields nothing → signal mining only
(unchanged behavior). Legacy presets skip all of this.

## Phase 7b — Compilation & series builder (next)

Per filled line the AI proposes content plans; the renderer learns
multi-clip assembly:
- **Compilation blueprint**: ordered segments (strongest hook first,
  escalation, loopable ending), target runtime, per-segment captions →
  trim + concat + transitions + unified subtitles → one MP4.
- **Series plan**: Part 1/2/3 with a consistent hook format.
- **Standalone queue**: singles ordered by score.

## Phase 7c — Production board UI + cross-video content lines

- Review page becomes a board: one column per line with quota progress
  ("Danger & peril 5/6 ⚠"), a "mine more" button (targeted re-mining job),
  drag-to-reorder compilation assembly.
- Exports page → **Content Lines**: clips from ALL videos accumulate into
  the same lines (pillars are fed from many sources).

## Phase 7d — Posting plan export

Per line: CSV/JSON posting plan (order, spacing, hooks/captions) matching
the batch-then-schedule-3-4-weeks workflow. Auto-posting stays out of scope.

## Artifacts (additive)

- `video_profile.json`: categories gain `quota`
- `mined_moments.json`: semantic nominations `{start, end, category, note}`
- `candidates.json`: candidates gain `suggested_category`
- Phase 7b: `content_plans.json` per video; compilation renders in `clips/`
