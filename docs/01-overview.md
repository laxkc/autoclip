# 01 — Product Overview

## One-liner

> AI finds the most reusable short-form moments from long videos you own or
> have rights to, and turns them into ready-to-post vertical clips.

## The loop

```text
User provides video (upload / owned YouTube link)
        ↓
Rights gate  (owned | permitted | CC | analysis-only)
        ↓
Ingest → Transcribe → Scenes → Signals
        ↓
Candidate windows (pure code, ~15 per video)
        ↓
Claude reasoning (score, hook, caption, reason — one batched call)
        ↓
Top 5 clips → human review (approve / trim / edit caption)
        ↓
Render on approve → 9:16 MP4, word-timed subtitles, hook overlay
        ↓
Feedback recorded (approved/rejected/edited) → future scoring tuning
```

## Rights policy

> **Revised 2026-07-10 (user decision):** the enforcement gate was removed —
> every video processes with full rendering and export, and the YouTube
> license is recorded as information only. Responsibility for rights on
> exported content sits with the user. The `rights_status` field and the
> render-stage check remain in the code but nothing sets `analysis_only`
> anymore. Watermark *removal* stays out of scope permanently.

## Original rights policy (historical)

Supported sources: user's own videos, videos with explicit permission,
Creative Commons, public domain / stock, user's own content library.

- Every video gets a `rights_status`: `owned | permitted | cc | analysis_only`.
- `analysis_only` videos: transcript + moment report allowed; **rendering and
  export are blocked in the pipeline code** (render stage raises, API refuses).
- Logo/watermark handling (Phase 4): detect → warn → require rights
  confirmation. **Never remove automatically. Never build removal.**
- No downloading of arbitrary copyrighted YouTube videos. YouTube import
  (Phase 2) requires CC license or user attestation of ownership.

## Target user & niche

Primary: the founders' own animal-content channel (funny/emotional/educational
animal clips). The preset system generalizes later to podcasts, sports,
interviews, documentaries.

## Explicitly out of scope

Auto-posting to platforms, downloader for arbitrary videos, watermark removal,
mobile app, building a timeline editor from scratch, cloud deployment (for now).

## Hardware budget

Apple M4, 16 GB RAM, macOS. One video job at a time. Whisper `medium` (int8)
is the largest resident (~3 GB). A 30-min 1080p video processes in ~12–18 min
unattended.
