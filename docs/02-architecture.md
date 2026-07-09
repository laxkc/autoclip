# 02 — Architecture

## Processes (full system, Phase 3 target)

```text
┌────────────────────────────────────────────────────────────┐
│  Next.js Dashboard (localhost:3000)                        │
│  Library → Rights gate → Job progress → Clip review →      │
│  Trim/caption editor → Export                              │
└──────────────────────────┬─────────────────────────────────┘
                           │ REST + SSE progress
┌──────────────────────────▼─────────────────────────────────┐
│  FastAPI (localhost:8000)                                  │
│  /videos /jobs /clips /exports + media file serving        │
└──────────────────────────┬─────────────────────────────────┘
                           │ job rows in SQLite (DB-as-queue)
┌──────────────────────────▼─────────────────────────────────┐
│  Worker process (polls jobs table)                         │
│  1 Ingest → 2 Audio → 3 Transcribe → 4 Scenes →            │
│  5 Signals → 6 Candidates → 7 Claude scoring → 8 Render    │
│  (3, 4, 5 run in parallel)                                 │
└───────┬───────────────────┬───────────────────┬────────────┘
        ▼                   ▼                   ▼
   SQLite DB         ~/AutoClip/library/    claude -p subprocess
                                            (docs/04)
```

Phase 1 runs the same worker stages directly from a CLI — no API/queue/UI.

## Why these choices

- **DB-as-queue** (jobs table polled by one worker): one user, one machine,
  sequential heavy jobs. Gives retries/progress/history with zero
  infrastructure. Swappable for a real queue later without changing stages.
- **Signals-then-LLM**: deterministic code narrows a 30-min video to ~15
  candidate windows; Claude reasons only over text summaries. Fast, nearly
  free, debuggable, and the signal heat-map UI falls out of it.
- **Preview from source, render on approve**: the review player seeks the
  source file to the clip range; rendering costs are paid only for approved
  clips.
- **All artifacts are JSON on disk**: every stage re-runnable and inspectable.

## Runtime data layout (outside the repo)

```text
~/AutoClip/
├── autoclip.db
└── library/{video_id}/
    ├── source.mp4          # original
    ├── meta.json           # ffprobe metadata + rights info
    ├── audio.wav           # 16 kHz mono
    ├── transcript.json     # whisper segments + word timestamps
    ├── scenes.json         # scene boundaries
    ├── signals.json        # per-second feature track
    ├── candidates.json     # pre-LLM candidate windows
    ├── llm_scores.json     # Claude verdicts (cached)
    ├── frames/             # 1 thumbnail per scene
    └── clips/
        ├── clip_01_funny_reaction_27s.mp4
        └── clip_01.json    # trim/caption/style used for the render
```

## Repo layout

```text
apps/worker/    # Python 3.12 uv project, package `autoclip`
  autoclip/
    cli.py            # Phase 1 entry: `autoclip process ...`
    config.py         # paths, model names, signal weights, claude binary
    schemas.py        # pydantic models (mirrors docs/05)
    library.py        # video library folder + meta management
    stages/           # ingest, audio, transcribe, scenes, signals,
                      # candidates, render  (one file per stage)
    llm/
      adapter.py      # public: score_candidates(video, candidates, preset)
      claude_code.py  # subprocess backend for `claude -p`
      prompts/        # preset rubric templates (docs/06)
    subtitles.py      # word-timed ASS generation
apps/api/       # Phase 2 (FastAPI)
apps/web/       # Phase 3 (Next.js + Tailwind + shadcn/ui)
docs/           # these docs
```

## Database schema (SQLite, Phase 2 — Phase 1 is files-only)

```text
videos    id, title, source_type (upload|youtube_own|library), source_url,
          file_path, duration, fps, width, height,
          rights_status (owned|permitted|cc|analysis_only), rights_note,
          created_at

jobs      id, video_id, stage, status (queued|running|done|failed),
          progress_pct, error, started_at, finished_at

clips     id, video_id, start_time, end_time, clip_type, score,
          score_breakdown (json), hook, caption, title_suggestion, reason,
          status (candidate|approved|rejected|exported),
          render_path, render_settings (json)

exports   id, clip_id, format (9:16|1:1|16:9), platform_preset, file_path,
          created_at

feedback  id, clip_id, decision (approved|rejected|edited), edit_delta (json)
```
