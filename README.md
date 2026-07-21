# AutoClip

> AI finds the most reusable short-form moments from long videos you own or
> have rights to, and turns them into ready-to-post vertical clips
> (9:16, subtitled, hooked) for TikTok / Reels / Shorts.

AutoClip runs **entirely on your local machine** (tuned for Apple Silicon,
16 GB). It ingests a long video, transcribes it, detects scenes and engagement
signals, uses Claude to reason about which moments are worth clipping, and
renders finished vertical clips with word-timed subtitles and hook overlays.

![AutoClip review workspace — interest timeline, clip candidates with scores, a live 9:16 preview, and the styling panel (layouts, caption presets, and color grades)](docs/screenshots/clips.png)

---

## Screenshots

|  |  |
|---|---|
| **Library** — every source video with clip/review status | **Content Lines** — clips from all videos accumulate into repeatable posting formats |
| ![Library](docs/screenshots/library.png) | ![Content Lines](docs/screenshots/content-lines.png) |

The **review workspace** (shown above): the AI's understanding of the video, an
interest timeline of selected moments, per-line clip candidates with scores, a
compilation builder, a live 9:16 preview, and a styling panel for layouts,
caption presets, and color grades.

---

## How it works

```text
Video (upload / owned YouTube link)
      ↓
Ingest → Transcribe → Scenes → Signals
      ↓
Candidate windows (pure code, ~15–30 per video)
      ↓
Claude reasoning — score, hook, caption, reason (batched calls)
      ↓
Top clips → human review (approve / trim / edit caption)
      ↓
Render on approve → 9:16 MP4, word-timed subtitles, hook overlay
      ↓
Feedback recorded → future scoring tuning
```

The pipeline is split into idempotent stages (`download → ingest → audio →
transcribe → scenes → signals → profile → candidates → scoring → planning`).
Each stage writes a JSON artifact to the video's library folder and can re-run
without redoing earlier stages.

## Rights policy

You are responsible for the rights to anything you process and export.
AutoClip records a `rights_status` for each video as **information only** and
does **not** gate rendering. It **detects** watermarks/logos and warns you, but
**never removes them** — that is permanently out of scope. See
[`docs/01-overview.md`](docs/01-overview.md) for the full policy.

---

## Architecture

| App | Stack | Role |
|---|---|---|
| `apps/worker` | Python 3.12 (uv) | Pipeline package `autoclip` — CLI, FastAPI API, and background worker |
| `apps/web`    | Next.js 16 / React 19 | Dashboard: library, review, effects, exports |
| `apps/engine` | Node / Revideo | Caption & overlay render engine |

All AI reasoning goes through a single adapter (`autoclip/llm/adapter.py`) that
shells out to the **Claude Code CLI** (`claude -p`). The pipeline is designed to
survive LLM failure — if a call errors, it falls back to signal-only scores and
keeps going.

**Runtime data lives outside the repo** in `~/AutoClip/`: a SQLite database
(metadata only) plus a per-video library folder holding the source media and
stage artifacts. Media and large JSON blobs are never stored in the DB or the
repo.

For the full design, read the numbered docs in [`docs/`](docs/) — start with
[`docs/02-architecture.md`](docs/02-architecture.md) and
[`docs/03-pipeline-stages.md`](docs/03-pipeline-stages.md).

---

## Requirements

- **macOS on Apple Silicon** (developed on M4, 16 GB). Other platforms may work
  but are untested.
- **Python 3.12** (pinned — 3.14 breaks ML wheels), managed by
  [`uv`](https://docs.astral.sh/uv/).
- **Node.js 20+** and npm.
- **[Claude Code CLI](https://docs.claude.com/en/docs/claude-code)** on your
  `PATH` (`claude`), authenticated. This is the LLM engine.
- `ffmpeg` is provided via the `static-ffmpeg` Python dependency; no system
  install needed.

## Setup

```bash
make sync          # uv sync (worker) + npm install (web)
```

## Run

```bash
make dev           # API (:8787) + worker + web dashboard (:3000)
```

Then open <http://localhost:3000>. The three processes can also be run
individually:

```bash
make api           # FastAPI on :8787
make worker        # background pipeline worker
make web           # Next.js dashboard on :3000
```

> Port note: the API uses **8787** (8000 is commonly taken). Override with
> `AUTOCLIP_API_PORT`.

## CLI

The worker package also ships a standalone CLI:

```bash
cd apps/worker

uv run autoclip process VIDEO.mp4                  # full pipeline (auto mode)
uv run autoclip process VIDEO.mp4 --no-llm --fast  # smoke test (tiny whisper, signal-only)
uv run autoclip presets                            # list scoring presets
```

## Tests

```bash
cd apps/worker && uv run pytest        # Python unit tests
cd apps/web && npx tsc --noEmit        # typecheck the dashboard
cd apps/web && node tests/e2e.mjs /path/to/small.mp4   # browser E2E (needs `make dev`)
```

---

## Configuration

AutoClip reads a few environment variables (all optional — sensible defaults
apply). See [`.env.example`](.env.example) for the full list. The most common:

| Variable | Default | Purpose |
|---|---|---|
| `AUTOCLIP_HOME` | `~/AutoClip` | Runtime data directory (DB + video library) |
| `AUTOCLIP_API_PORT` | `8787` | FastAPI port |
| `AUTOCLIP_CLAUDE_BINARY` | `claude` | Path to the Claude Code CLI |
| `AUTOCLIP_CLAUDE_MODEL` | `sonnet` | Model used for reasoning calls |

## Repository layout

```text
apps/worker/   Python pipeline package `autoclip` (CLI + API + worker)
apps/web/      Next.js dashboard
apps/engine/   Revideo caption/overlay render engine
docs/          Design docs (numbered 01–15) — the source of truth
CLAUDE.md      Working rules for AI assistants and contributors
Makefile       dev / sync / test targets
```

## Documentation

The `docs/` folder is the design source of truth. Key entries:

| Doc | Covers |
|---|---|
| `01-overview.md` | Product, rights policy, non-goals |
| `02-architecture.md` | Processes, storage layout, DB schema |
| `03-pipeline-stages.md` | The pipeline stages, inputs/outputs |
| `04-agentic-reasoning.md` | The Claude reasoning contract |
| `05-schemas.md` | JSON artifact schemas |
| `09-content-production-brain.md` | Content lines, yield quotas, compilation builder |
| `11-adaptive-layouts.md` | Render layouts, AI-chosen per clip |
| `12-ui-design-system.md` | Dashboard design system |

---

## Status

Active development. Phase 1 (CLI pipeline) is complete; the API and web
dashboard are in place. See [`docs/07-build-phases.md`](docs/07-build-phases.md)
for the phase plan and current status.
