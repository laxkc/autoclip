# 03 — Pipeline Stages

Every stage: reads earlier artifacts from the video's library folder, writes
its own JSON artifact, is **idempotent** (skips itself if its artifact exists,
unless `--force`), and updates job progress. A failed stage re-runs without
redoing earlier stages.

```text
0 Rights gate → 1 Ingest → 2 Audio → ┬ 3 Transcribe ┬ → 6 Candidates
                                     ├ 4 Scenes     ┤        ↓
                                     └ 5 Signals    ┘   7 Claude scoring
                                                              ↓
                                                         8 Render
```

## Stage 0 — Rights gate (before any processing)

- Upload path: required rights selector → `owned | permitted | cc | analysis_only`,
  stored in `meta.json` (and DB in Phase 2).
- YouTube path (Phase 2): `yt-dlp --dump-json` metadata only. Import allowed if
  license is Creative Commons OR user attests ownership. Otherwise register as
  `analysis_only`.
- Enforcement: Stage 8 raises `RightsError` for `analysis_only`; the export API
  refuses. Not just a UI check.

## Stage 1 — Ingest → `meta.json`

Copy source into `~/AutoClip/library/{video_id}/source.mp4`. Run `ffprobe`
(json output) for duration, fps, width, height, codec. Write `meta.json`
(schema in docs/05) including title, source_type, rights_status.

## Stage 2 — Audio → `audio.wav` + loudness track

`ffmpeg -i source.mp4 -ac 1 -ar 16000 audio.wav`. While audio is in hand,
compute RMS loudness per 0.5 s window (numpy over the WAV) — stored later into
`signals.json` by stage 5 (stage 2 writes `loudness.json` as an intermediate).

## Stage 3 — Transcribe → `transcript.json`

faster-whisper, model `medium`, `compute_type=int8`, `word_timestamps=True`,
`vad_filter=True`. `--fast` flag switches to `tiny` for smoke tests.
Output: segments `{start, end, text, words[{word, start, end}]}` + detected
language. **Empty transcript is valid** (pure animal footage) — downstream
scoring then leans on visual/audio signals only.

## Stage 4 — Scenes → `scenes.json`

PySceneDetect `ContentDetector` (default threshold 27). Output: list of
`{start, end}` scenes. Scenes/sentences are the snap boundaries for clips —
never cut mid-motion or mid-word.

## Stage 5 — Signals → `signals.json`

One row per second, aligned across the video (schema in docs/05):

| signal | source | finds |
|---|---|---|
| `audio_energy` | stage 2 RMS | loud moments, screams, laughter |
| `audio_spike` | delta vs 10 s rolling average | sudden sounds, reactions |
| `silence` | whisper VAD gaps | boring parts / dramatic pauses |
| `motion` | OpenCV grayscale frame-diff @ 2 fps | action, sudden movement |
| `scene_change` | stage 4 boundaries | visual novelty |
| `speech_density` | words/sec from transcript | explanation vs dead air |

All signals normalized to 0–1 over the video.

Phase 4.1 adds YOLOv8n detections at ~1 fps (weights in `~/AutoClip/models/`,
COCO person + animal classes, disable with `AUTOCLIP_SUBJECTS=0`):

| signal | meaning |
|---|---|
| `subject_presence` | 1.0 animal in frame, 0.6 person only, 0 none |
| `subject_size` | largest subject bbox area fraction (normalized) |
| `subject_cx` | horizontal center of biggest subject, 0–1 (NOT normalized — drives crop) |

A cached pre-Phase-4 `signals.json` is upgraded in place (subject columns
appended) without recomputing the other signals.

## Stage 6 — Candidates → `candidates.json` (pure code, no AI)

```text
1. interest[t] = Σ weight_s × signal_s[t]      (weights in config, per preset)
2. Find local peaks above threshold
3. Expand each peak to nearest scene AND sentence boundaries
4. Merge windows that overlap or sit < 3 s apart
5. Clamp to 15–60 s; drop windows whose boring ratio (silence & low motion)
   exceeds 40%
6. Keep top ~15 by mean interest (more than the final 5 → Claude has choices)
```

Each candidate carries: id, start, end, transcript excerpt (±10 s context),
and a signal summary string ("motion spike at 0:44, loudness spike at 0:45,
scene change at 0:47") — this is exactly what Claude sees.

## Stage 7 — Claude scoring → `llm_scores.json`

One batched `claude -p` call for all candidates. Full contract in
**docs/04-agentic-reasoning.md**. On LLM failure after retry: fall back to
signal-only scores (hook/caption fields empty, `reason = "signal-only
fallback"`). Top 5 by score become clips.

## Stage 8 — Render → `clips/clip_NN_*.mp4` (+ sidecar json)

Blocked for `analysis_only` videos. Per approved clip:

```text
1. Trim: re-encode from start to end (frame-accurate)
2. Frame per the clip's **layout** (docs/11): `crop` (subject-tracked
   full-bleed), `blur` (full frame + blurred fill), `headline` (persistent
   title card above the full frame), `stack` (two speaker crops). Subject
   position: SAM3 track > YOLO median > center; user crop offset wins
3. Subtitles: word-timed ASS from whisper words — 2–3 words per line,
   bold, white with black outline, active-word highlight color
4. Hook overlay: hook text as top-third title card for first 2.5 s
5. Audio: ffmpeg loudnorm (I=-16, TP=-1.5, LRA=11)
6. Encode: h264_videotoolbox 1080×1920, ~8 Mbps, AAC 192k, +faststart
```

Sidecar `clip_NN.json` records exact trim/caption/style used (re-render
reproducibility).
