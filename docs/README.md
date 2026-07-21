# AutoClip Documentation

These are the **design and architecture references** for AutoClip — the source
of truth behind the implementation. They are written for contributors and are
more detailed than the top-level [README](../README.md), which is the best
starting point if you just want to run the app.

The documents are numbered in roughly the order the system was designed. Some
later documents supersede earlier ones (noted below).

## Start here

| # | Document | What it defines |
|---|---|---|
| 01 | [Product Overview](01-overview.md) | Product, rights policy, and what we deliberately do **not** build |
| 02 | [Architecture](02-architecture.md) | Processes, storage layout, and the DB schema |
| 03 | [Pipeline Stages](03-pipeline-stages.md) | The worker stages and their inputs/outputs |

## Reasoning & data contracts

| # | Document | What it defines |
|---|---|---|
| 04 | [Agentic Reasoning](04-agentic-reasoning.md) | The Claude reasoning contract — how `claude -p` is invoked, prompt structure, JSON contract, fallbacks |
| 05 | [Data Schemas](05-schemas.md) | JSON artifact schemas (source of truth for the pydantic models) |

## Content intelligence

| # | Document | What it defines |
|---|---|---|
| 08 | [Dynamic Categories](08-dynamic-categories.md) | Two-pass profile → dynamic per-video categories |
| 09 | [Content Production Brain](09-content-production-brain.md) | Content lines with yield quotas, per-line mining, compilation builder |

## Rendering & presentation

| # | Document | What it defines |
|---|---|---|
| 10 | [SAM 3 Service API](10-sam3-service-api.md) | SAM 3 visual-tracking GPU service contract (optional) |
| 11 | [Adaptive Layouts](11-adaptive-layouts.md) | The render layouts, chosen per clip |
| 12 | [UI Design System](12-ui-design-system.md) | Properties panel, icons, score rings, brand defaults |
| 13 | [Effects & Audio Suite](13-effects-suite.md) | Music/ducking, punch-zooms, translated captions, mask effects |

## Presets, templates & phases

| # | Document | What it defines |
|---|---|---|
| 06 | [Presets & Scoring Rubrics](06-presets.md) | Legacy preset rubrics — **superseded by** [08](08-dynamic-categories.md) |
| 14 | [Template Looks v2](14-template-looks.md) | Editing templates — **superseded by** [15](15-preset-system.md) |
| 15 | [Per-dimension Preset System](15-preset-system.md) | Current preset system (Phase 13) |
| 07 | [Build Phases & Status](07-build-phases.md) | The phase plan and current build status |

---

Screenshots used in the README live in [`screenshots/`](screenshots/).
