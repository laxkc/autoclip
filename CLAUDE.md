# AutoClip — Local Clip Intelligence Pipeline

AI system that takes a long video the user owns, finds high-retention moments,
and produces ready-to-post vertical clips (9:16, subtitled, hooked) for
TikTok / Reels / Shorts. Runs entirely on the user's own machine —
cross-platform (macOS / Linux / Windows), primarily developed and tested on
Apple Silicon. 16 GB RAM recommended.

## Read these docs before changing anything

| Doc | What it defines |
|---|---|
| `docs/01-overview.md` | Product, rights policy, what we do NOT build |
| `docs/02-architecture.md` | Processes, storage layout, DB schema |
| `docs/03-pipeline-stages.md` | The 8 worker stages, their inputs/outputs |
| `docs/04-agentic-reasoning.md` | **The Claude reasoning contract** — how `claude -p` is invoked, prompt structure, JSON contract, fallbacks |
| `docs/05-schemas.md` | JSON artifact schemas (source of truth for pydantic models) |
| `docs/06-presets.md` | Legacy preset rubrics (superseded by dynamic categories) |
| `docs/07-build-phases.md` | Phase plan + acceptance criteria; current phase status |
| `docs/08-dynamic-categories.md` | Two-pass profile → dynamic per-video categories |
| `docs/09-content-production-brain.md` | **Current design**: content lines with yield quotas, per-line mining, compilation builder |
| `docs/10-sam3-service-api.md` | SAM 3 GPU service contract + live integration status |
| `docs/11-adaptive-layouts.md` | Four render layouts, AI-chosen per clip |
| `docs/12-ui-design-system.md` | Properties panel anatomy, icons, score rings, brand defaults |
| `docs/13-effects-suite.md` | Music/ducking, punch-zooms, translated captions, mask effects (gated) |

## Layout

- `apps/worker/` — Python 3.12 (uv-managed) pipeline package `autoclip`. Phase 1 = CLI.
- `apps/api/` — FastAPI (Phase 2).
- `apps/web/` — Next.js dashboard (Phase 3).
- Runtime data lives OUTSIDE the repo: `~/AutoClip/` (SQLite DB + video library).

## Commands

```bash
make dev            # api (:8787 — 8000 is taken on this machine) + worker + web (:3000)
make sync           # uv sync + npm install

cd apps/worker
uv run autoclip process VIDEO.mp4                  # full pipeline (auto mode)
uv run autoclip process VIDEO.mp4 --no-llm --fast  # smoke test (tiny whisper, signal-only)

cd apps/web
npx tsc --noEmit                                   # typecheck
node tests/e2e.mjs /path/to/small.mp4              # browser E2E (needs make dev running)
```

## Hard rules

1. **Rights gate is enforced in code, not just UI.** Videos with
   `rights_status = analysis_only` must never reach the render/export stages.
2. **Never build watermark/logo removal.** Detection + warning only.
3. **Stages are idempotent.** Each writes its JSON artifact to the video's
   library folder and can re-run without redoing earlier stages. Skip a stage
   if its artifact already exists (unless `--force`).
4. **LLM calls go through `autoclip/llm/adapter.py` only.** One batched call
   per video. Never call `claude` directly from a stage. The pipeline must
   survive LLM failure (fall back to signal-only scores).
5. **Heavy data on disk, metadata in SQLite.** Never store media or large JSON
   blobs in the DB.
6. Python is pinned to **3.12** (3.14 breaks ML wheels). Use `uv run`, never
   bare `python3`.
