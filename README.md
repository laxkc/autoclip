<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/brand/autoclip-logo-dark.svg">
  <img alt="AutoClip" src="docs/brand/autoclip-logo-light.svg" width="440">
</picture>

**Turn long videos into ready-to-post vertical clips — locally, on your own machine.**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![Node 20+](https://img.shields.io/badge/Node-20%2B-339933.svg?logo=node.js&logoColor=white)](https://nodejs.org/)
[![Next.js 16](https://img.shields.io/badge/Next.js-16-000000.svg?logo=next.js&logoColor=white)](https://nextjs.org/)
[![Platforms: macOS | Linux | Windows](https://img.shields.io/badge/Platforms-macOS%20%7C%20Linux%20%7C%20Windows-lightgrey.svg)](#platforms--requirements)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

</div>

AutoClip finds the most reusable short-form moments in a long video you own —
and turns them into finished vertical clips (9:16, subtitled, hooked) for
TikTok, Reels, and Shorts. It transcribes the video, detects scenes and
engagement signals, uses Claude to reason about which moments are worth
clipping, and renders publish-ready clips with word-timed captions and hook
overlays. Everything runs on your own machine — your media never leaves it.

![AutoClip review workspace — interest timeline, clip candidates with scores, a live 9:16 preview, and the styling panel (layouts, caption presets, and color grades)](docs/screenshots/clips.png)

## Table of Contents

- [Features](#features)
- [Screenshots](#screenshots)
- [How it works](#how-it-works)
- [Platforms & requirements](#platforms--requirements)
- [Installation](#installation)
- [Usage](#usage)
- [Configuration](#configuration)
- [Architecture](#architecture)
- [Project layout](#project-layout)
- [Documentation](#documentation)
- [Rights & responsible use](#rights--responsible-use)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [License](#license)

## Features

- **Local-first & private** — the full pipeline runs on your machine; source
  media and transcripts never leave it.
- **Smart moment discovery** — transcription (word-timed), scene detection,
  motion/loudness/audio-spike signals, and subject detection combine into
  scored candidate windows.
- **Claude-powered reasoning** — scores each moment and writes a hook, caption,
  and rationale. Degrades gracefully to signal-only scores if the LLM is
  unavailable.
- **Content lines** — clips from every video accumulate into reusable posting
  formats, with a compilation builder that stitches beats into a single clip.
- **Adaptive layouts** — Crop, Blur, Headline, and Stack layouts, chosen per
  clip to fit 9:16.
- **Styling presets** — caption styles (Hormozi, Beast, Karaoke, Neon, and
  more) and color grades, previewed live.
- **Effects & audio** — background music with ducking, punch-zooms, subtle
  motion zoom, and a progress bar overlay.
- **Multi-language captions & dubbing** — translated captions and voice dubs
  across several languages.
- **Human-in-the-loop review** — approve, trim, or edit before rendering;
  feedback tunes future scoring.
- **Rights-aware** — records rights status and detects watermarks/logos
  (warns only — never removes them).

## Screenshots

|  |  |
|---|---|
| **Add a video** — upload a file or paste an owned YouTube link, with an optional focus hint | **Live pipeline** — every stage runs locally with live progress |
| ![Add a video](docs/screenshots/new-video.png) | ![Live processing pipeline](docs/screenshots/processing.png) |
| **Library** — every source video with clip/review status | **Content Lines** — clips from all videos accumulate into repeatable posting formats |
| ![Library](docs/screenshots/library.png) | ![Content Lines](docs/screenshots/content-lines.png) |

The **review workspace** (shown at the top): the AI's understanding of the
video, an interest timeline of selected moments, per-line clip candidates with
scores, a compilation builder, a live 9:16 preview, and a styling panel for
layouts, caption presets, and color grades.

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

## Platforms & requirements

AutoClip is a cross-platform desktop application. It runs locally on:

| Platform | Status |
|---|---|
| **macOS** (Apple Silicon) | Primary development & test target; hardware-accelerated encoding |
| **macOS** (Intel), **Linux**, **Windows** | Supported; software encoding (`libx264`) fallback |

> **Encoding note:** rendering uses Apple's `h264_videotoolbox` when available
> and automatically falls back to CPU-based `libx264` elsewhere — output is the
> same, but encoding is slower off Apple hardware. The optional SAM 3 visual
> tracking service currently assumes Apple hardware for its proxy encode.

**Prerequisites:**

- **Python 3.12** — pinned (newer versions break some ML wheels). Managed by
  [`uv`](https://docs.astral.sh/uv/).
- **Node.js 20+** and npm.
- **[Claude Code CLI](https://docs.claude.com/en/docs/claude-code)** on your
  `PATH` as `claude`, authenticated. This is the reasoning engine.
- **~8 GB free disk** for ML models on first run; **16 GB RAM recommended**.
- **GPU is optional** — only the SAM 3 visual-tracking feature uses one.
- `ffmpeg`/`ffprobe` are bundled via the `static-ffmpeg` dependency — no system
  install required (a system `ffmpeg` on `PATH` is used automatically if present).

## Installation

```bash
git clone https://github.com/laxman-kc/autoclip.git
cd autoclip
make sync          # uv sync (worker) + npm install (web)
```

## Usage

### Dashboard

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

> **Port note:** the API uses **8787** (8000 is commonly taken). Override with
> `AUTOCLIP_API_PORT`.

### CLI

The worker package ships a standalone CLI:

```bash
cd apps/worker

uv run autoclip process VIDEO.mp4                  # full pipeline (auto mode)
uv run autoclip process VIDEO.mp4 --no-llm --fast  # smoke test (tiny whisper, signal-only)
uv run autoclip presets                            # list scoring presets
```

### Tests

```bash
cd apps/worker && uv run pytest                        # Python unit tests
cd apps/web && npx tsc --noEmit                        # typecheck the dashboard
cd apps/web && node tests/e2e.mjs /path/to/small.mp4   # browser E2E (needs `make dev`)
```

## Configuration

All configuration is via optional environment variables (sensible defaults
apply). See [`.env.example`](.env.example) for the full list. The most common:

| Variable | Default | Purpose |
|---|---|---|
| `AUTOCLIP_HOME` | `~/AutoClip` | Runtime data directory (DB + video library) |
| `AUTOCLIP_API_PORT` | `8787` | FastAPI port |
| `AUTOCLIP_CLAUDE_BINARY` | `claude` | Path to the Claude Code CLI |
| `AUTOCLIP_CLAUDE_MODEL` | `sonnet` | Model used for reasoning calls |

## Architecture

| App | Stack | Role |
|---|---|---|
| `apps/worker` | Python 3.12 (uv) | Pipeline package `autoclip` — CLI, FastAPI API, and background worker |
| `apps/web`    | Next.js 16 / React 19 | Dashboard: library, review, styling, exports |
| `apps/engine` | Node / Revideo | Caption & overlay render engine |

All AI reasoning goes through a single adapter (`autoclip/llm/adapter.py`) that
shells out to the **Claude Code CLI** (`claude -p`). The pipeline is designed to
survive LLM failure — if a call errors, it falls back to signal-only scores and
keeps going.

**Runtime data lives outside the repo** in `~/AutoClip/`: a SQLite database
(metadata only) plus a per-video library folder holding source media and stage
artifacts. Media and large JSON blobs are never stored in the DB or the repo.

See [`docs/02-architecture.md`](docs/02-architecture.md) for processes, storage
layout, and the DB schema.

## Project layout

```text
apps/worker/   Python pipeline package `autoclip` (CLI + API + worker)
apps/web/      Next.js dashboard
apps/engine/   Revideo caption/overlay render engine
docs/          Design & architecture docs (see docs/README.md)
CLAUDE.md      Working rules for contributors and AI assistants
Makefile       dev / sync / test targets
```

## Documentation

The [`docs/`](docs/) folder holds the design and architecture references.
Start with the [documentation index](docs/README.md). Highlights:

| Doc | Covers |
|---|---|
| [`01-overview.md`](docs/01-overview.md) | Product, rights policy, non-goals |
| [`02-architecture.md`](docs/02-architecture.md) | Processes, storage layout, DB schema |
| [`03-pipeline-stages.md`](docs/03-pipeline-stages.md) | The pipeline stages, inputs/outputs |
| [`04-agentic-reasoning.md`](docs/04-agentic-reasoning.md) | The Claude reasoning contract |
| [`05-schemas.md`](docs/05-schemas.md) | JSON artifact schemas |
| [`09-content-production-brain.md`](docs/09-content-production-brain.md) | Content lines & compilation builder |
| [`11-adaptive-layouts.md`](docs/11-adaptive-layouts.md) | Render layouts |
| [`12-ui-design-system.md`](docs/12-ui-design-system.md) | Dashboard design system |

## Rights & responsible use

You are responsible for the rights to anything you process and export. AutoClip
records a `rights_status` for each video as **information only** and does **not**
gate rendering. It **detects** watermarks/logos and warns you, but **never
removes them** — that is permanently out of scope. See
[`docs/01-overview.md`](docs/01-overview.md) for the full policy.

## Roadmap

Active development. Phase 1 (CLI pipeline) is complete; the API and web
dashboard are in place. See [`docs/07-build-phases.md`](docs/07-build-phases.md)
for the phase plan and current status.

## Contributing

Contributions are welcome. Please read [`CONTRIBUTING.md`](CONTRIBUTING.md) for
the dev setup, coding conventions, and commit style, and see
[`CLAUDE.md`](CLAUDE.md) for the project's hard rules. Security issues:
[`SECURITY.md`](SECURITY.md).

## License

Distributed under the MIT License. See [`LICENSE`](LICENSE).
