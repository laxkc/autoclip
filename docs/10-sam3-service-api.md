# 10 — SAM 3 Visual Tracking Service (API contract)

AutoClip runs local-first (M4, no CUDA). SAM 3 requires a CUDA GPU
(verified: PyTorch ≥2.7, CUDA ≥12.6, 848M params, 3.45 GB gated checkpoint),
so it runs as a **separate cloud GPU service the user deploys**. This doc is
the contract: build the service to expose exactly this API and AutoClip
will integrate against it.

## Design principles

- **Service stays dumb.** It returns raw tracks (who/where/when). Event
  derivation ("animal enters", "two subjects approach"), crop-path
  smoothing, scoring, and all reasoning stay in AutoClip.
- **Candidate windows only.** AutoClip never sends whole videos for
  tracking — one upload per video, then per-window track requests
  (15–60 s each, ~10–40 per video).
- **Async jobs.** Same pattern as AutoClip's own worker: submit → poll.
- If the service is unreachable or `AUTOCLIP_SAM3_URL` is unset, AutoClip
  silently falls back to local YOLO — the pipeline must never depend on it.

## Authentication

Every request: `Authorization: Bearer <token>` (shared secret; AutoClip
reads `AUTOCLIP_SAM3_URL` + `AUTOCLIP_SAM3_TOKEN` from env). Reject
anything else with 401. Do not expose the service unauthenticated.

## Endpoints

### 1. `GET /health`
```json
{"ok": true, "model": "sam3", "version": "<checkpoint tag>",
 "gpu": "L4 24GB", "queue_depth": 0}
```
AutoClip probes this at worker start; non-200 → SAM 3 features disabled
for the session.

### 2. `POST /videos` — one-time upload per source video
Multipart: `file` (mp4, ≤2 GB). AutoClip sends a 720p copy.
```json
{"video_id": "sv_ab12cd", "duration": 2964.2, "width": 1280, "height": 720}
```
- `409` if an identical file (content hash) already exists — return the
  existing id (idempotent re-uploads).
- `DELETE /videos/{video_id}` removes it; storage is a cache, AutoClip
  re-uploads on 404.

### 3. `POST /videos/{video_id}/track` — the core call
```json
{
  "start": 1723.5,
  "end": 1769.0,
  "prompts": ["duckling", "adult duck", "person"],
  "fps": 4,
  "max_objects": 6,
  "masks": false
}
```
- `prompts`: 1–8 short noun phrases (SAM 3 text prompting). AutoClip
  derives them from the video profile (subjects the AI already named).
- `fps`: sampling rate, 1–8 (default 4). `masks`: default false — boxes
  only; RLE masks only when explicitly requested (payload size).
- Window length ≤120 s; reject longer with 422.

Response (job pattern):
```json
{"job_id": "tj_9f3k2"}
```

### 4. `GET /jobs/{job_id}`
```json
{
  "job_id": "tj_9f3k2",
  "status": "queued | running | done | failed",
  "error": null,
  "result": {
    "video_id": "sv_ab12cd",
    "start": 1723.5, "end": 1769.0, "fps": 4,
    "tracks": [
      {
        "track_id": 1,
        "concept": "duckling",
        "first_seen": 1724.0, "last_seen": 1768.5,
        "frames": [
          {"t": 1724.0, "box": [0.41, 0.55, 0.12, 0.18], "score": 0.93}
        ]
      }
    ]
  }
}
```
- `box` is `[cx, cy, w, h]` **normalized 0–1** (resolution-independent —
  AutoClip maps it onto its own render geometry).
- One entry per sampled frame where the object is visible; gaps mean
  occlusion/absence (AutoClip infers enter/exit events from gaps).
- Keep results ≥1 h for re-polling; then they may be evicted.

### 5. `POST /videos/{video_id}/find` (optional, phase 2)
Open-vocabulary presence scan for visual mining — coarse sweep of the
whole video at low fps:
```json
{"prompts": ["pangolin", "close-up animal face"], "fps": 0.5}
```
→ job whose result is `{"hits": [{"concept": "...", "t": 812.0,
"score": 0.9, "box": [...]}]}`. This powers "find every X moment" mining
for subjects beyond YOLO's 80 classes. Implement only after /track works.

## Error semantics

- `400` malformed, `401` bad token, `404` unknown video/job (AutoClip
  re-uploads on video 404), `422` invalid params (window too long, fps out
  of range), `429` queue full (AutoClip backs off 30 s, retries twice),
  `500` with `{"error": "..."}` (job marked failed, AutoClip falls back to
  YOLO for that window).
- Jobs that die must end `failed` with an error string — never stuck
  `running` (AutoClip times out polls at 5 min/window).

## Performance & sizing expectations

- Budget: a 45 s window at 4 fps = ~180 frames; target **< 60 s
  wall-clock per window** on a 24 GB card (L4 / A10G / RTX 4090 class —
  fp16 weights ~1.7 GB, plenty of headroom). Ultralytics measured ~2.9 s
  per image on an RTX PRO 6000 for dense scenes; simple animal scenes with
  ≤8 prompts should be much faster. Measure and report real numbers in
  `/health` (e.g. `"ms_per_frame": 350`).
- One GPU job at a time; queue the rest (AutoClip sends windows
  sequentially anyway).
- A full documentary (~25 windows) ≈ 25 GPU-minutes worst case — on a
  ~$0.50/hr L4 that's ~$0.20/video. If it's slower than that, lower the
  default fps to 2.

## Deployment notes for the GPU box (verified against Meta's repo)

- Python ≥3.12, `torch==2.10.0` + torchvision from the `cu128` index,
  CUDA ≥12.6 driver.
- Checkpoint is **gated**: request access to SAM 3 on Hugging Face with a
  Meta-approved account, then `hf auth login` on the box before first run.
- License is the custom **SAM License** (not Apache) — read it once and
  confirm your use is compliant before wiring into a product.
- Wrap with FastAPI/uvicorn (mirrors AutoClip's own stack); store uploads
  on local NVMe; HTTPS via the provider's ingress or a tunnel; keep the
  bearer token out of the repo.
- Suggested platforms: RunPod / Modal / Lambda — anything with an L4/A10G
  and persistent volume for the 3.45 GB checkpoint + video cache.

## Acceptance test (run before telling AutoClip about the service)

```bash
curl -H "Authorization: Bearer $TOKEN" $URL/health
curl -H "Authorization: Bearer $TOKEN" -F file=@sample_720p.mp4 $URL/videos
curl -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"start": 10, "end": 40, "prompts": ["dog"], "fps": 4}' \
  $URL/videos/<id>/track
# poll GET /jobs/<id> until done; verify tracks[].frames[].box values
# are 0-1 normalized and timestamps fall inside [10, 40]
```

## Integration status — LIVE (2026-07-10)

The user's service runs on an NVIDIA L4, reached via SSH tunnel at
`http://localhost:8001` (no auth; direct IP firewalled). Differences from
the draft contract adopted: no bearer token, `status: "error"` (not
"failed"), `tracks` keyed by concept, `/find` returns `moments` time
ranges. Integrated in `autoclip/sam3.py` + pipeline:
- profile now names `visual_subjects`; when speech coverage < 25% and the
  service is healthy, `/find` nominates windows and `/track` events
  ("N ducklings in frame", enters/exits/close-up/converge) are appended to
  candidate signal summaries before scoring
- render crop prefers the SAM3 primary-subject center (cached per window)
  over the YOLO median; user-set offset still wins
- verified end-to-end on a fully silent duckling video: 12/15 candidates
  enriched, 9 clips with visually-derived hooks, no fallback
- fix found: videos with NO audio stream crashed the audio stage — it now
  synthesizes silence

## REQUESTED: masks support on /track (for Phase 10 effects — docs/13)

Probed 2026-07-10: `masks: true` is accepted but frames contain boxes
only. To unlock spotlight / background-blur / motion-trail effects,
extend `/track` responses when `masks: true`:

```json
{ "t": 20.5, "box": [0.45, 0.86, 0.07, 0.21],
  "mask": {"size": [720, 1280], "counts": "<COCO RLE string>"} }
```

- COCO-style RLE (`pycocotools.mask.encode`, counts as utf-8 string),
  size = [height, width] of the 720p stored copy.
- Only needed at the request's fps (AutoClip interpolates by holding
  masks between samples); expect requests at fps 4, ≤60s windows,
  1 concept prompt when effects are the purpose.
- Payload guidance: a 60s window at 4fps with one object ≈ 240 RLE
  strings ≈ 1-3 MB — acceptable.

## What AutoClip will do with it (original integration plan)

1. `config`: `AUTOCLIP_SAM3_URL` / `AUTOCLIP_SAM3_TOKEN`; health-probe at
   worker start.
2. Signals stage: for candidate windows, request tracks with prompts from
   the video profile; derive event strings (enter/exit/approach/count
   change) appended to `signal_summary` — richer input for Claude scoring,
   especially on no-speech footage.
3. Render stage: replace the static median crop with a smoothed per-frame
   crop path from the primary subject's track.
4. Mining (`/find`): open-vocab visual mining for no-speech videos —
   nominations from concept hits instead of transcript.
5. Fallback everywhere: no URL, failed health, failed job → current YOLO
   behavior, unchanged.
