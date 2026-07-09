# 05 — Data Schemas (JSON artifacts)

Source of truth for the pydantic models in `autoclip/schemas.py`. All times
are seconds (float) from video start. All schemas are additive — new optional
fields OK, never repurpose existing ones.

## meta.json

```json
{
  "video_id": "v_20260709_a1b2c3",
  "title": "Animal Rescue Compilation",
  "source_type": "upload",              // upload | youtube_own | library
  "source_url": null,
  "rights_status": "owned",             // owned | permitted | cc | analysis_only
  "rights_note": "my own channel",
  "duration": 1834.2,
  "fps": 29.97,
  "width": 1920,
  "height": 1080,
  "video_codec": "h264",
  "created_at": "2026-07-09T12:00:00"
}
```

## transcript.json

```json
{
  "language": "en",
  "model": "medium",
  "segments": [
    {
      "start": 42.1, "end": 45.8,
      "text": "Nobody expected the dog to do this",
      "words": [{"word": "Nobody", "start": 42.1, "end": 42.4}, ...]
    }
  ]
}
```

Empty `segments` is valid (no speech).

## scenes.json

```json
{ "detector": "content", "threshold": 27.0,
  "scenes": [{"start": 0.0, "end": 8.3}, {"start": 8.3, "end": 17.1}, ...] }
```

## signals.json

Column-oriented, one value per second, all normalized 0–1:

```json
{
  "seconds": 1834,
  "columns": {
    "audio_energy":   [0.12, 0.15, ...],
    "audio_spike":    [0.0,  0.0,  ...],
    "silence":        [1.0,  0.0,  ...],
    "motion":         [0.05, 0.72, ...],
    "scene_change":   [0.0,  1.0,  ...],
    "speech_density": [0.0,  0.45, ...]
  }
}
```

## candidates.json

```json
{
  "preset": "funny",
  "candidates": [
    {
      "id": 3,
      "start": 42.5, "end": 68.2,
      "interest": 0.81,
      "transcript_excerpt": "…±10 s context…",
      "signal_summary": "motion spike at 0:44 (0.91), loudness spike at 0:45 (0.87), scene change at 0:47; silence ratio 8%",
      "scene_aligned": true
    }
  ]
}
```

## llm_scores.json

```json
{
  "backend": "claude-code",
  "model": "sonnet",
  "preset": "funny",
  "fallback": false,
  "verdicts": [ { ...ClipVerdict, see docs/04 response contract... } ]
}
```

## clips/clip_NN.json (render sidecar)

```json
{
  "clip_id": "clip_01",
  "video_id": "v_20260709_a1b2c3",
  "start": 41.0, "end": 68.2,
  "clip_type": "funny_animal_reaction",
  "score": 8.7,
  "hook": "This dog's reaction is too funny",
  "caption": "...",
  "format": "9:16",
  "crop_x_offset": 0,
  "subtitle_style": "viral_bold",
  "output": "clip_01_funny_reaction_27s.mp4",
  "rendered_at": "2026-07-09T12:31:00"
}
```
