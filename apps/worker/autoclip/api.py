"""FastAPI app (Phase 2): upload / youtube ingest / jobs / clips / render /
feedback / media serving. Run with: uv run autoclip-api

Rights enforcement (docs/01): the render endpoint refuses analysis_only
videos here AND the render stage refuses again in the worker.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select

from . import config, db
from .library import VideoLibrary, make_video_id

app = FastAPI(title="AutoClip API", version="0.1.0")

from fastapi.middleware.cors import CORSMiddleware  # noqa: E402

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["*"], allow_headers=["*"],
)

UPLOADS_DIR = config.AUTOCLIP_HOME / "uploads"

RIGHTS = {"owned", "permitted", "cc", "analysis_only"}


def _video_or_404(s, video_id: str) -> db.Video:
    video = s.get(db.Video, video_id)
    if not video:
        raise HTTPException(404, "video not found")
    return video


def _video_dict(v: db.Video) -> dict:
    return {c.name: getattr(v, c.name) for c in db.Video.__table__.columns}


def _job_dict(j: db.Job) -> dict:
    return {c.name: getattr(j, c.name) for c in db.Job.__table__.columns}


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.post("/videos")
async def upload_video(
    file: UploadFile = File(...),
    rights: str = Form(...),
    preset: str = Form("auto"),
    rights_note: str = Form(""),
    fast: bool = Form(False),
    focus_hint: str = Form(""),
):
    if rights not in RIGHTS:
        raise HTTPException(422, f"rights must be one of {sorted(RIGHTS)}")
    if preset not in config.PRESETS:
        raise HTTPException(422, f"unknown preset '{preset}'")

    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    dest = UPLOADS_DIR / (file.filename or "upload.mp4")
    with dest.open("wb") as f:
        shutil.copyfileobj(file.file, f)

    video_id = make_video_id(dest)
    s = db.session()
    try:
        if not s.get(db.Video, video_id):
            s.add(db.Video(
                id=video_id, title=dest.stem, source_type="upload",
                file_path=str(dest), rights_status=rights,
                rights_note=rights_note,
            ))
        job = db.Job(video_id=video_id, kind="process",
                     params={"preset": preset, "fast": fast,
                             "focus_hint": focus_hint})
        s.add(job)
        s.commit()
        return {"video_id": video_id, "job_id": job.id}
    finally:
        s.close()


class YouTubeIn(BaseModel):
    url: str
    claim: str = "analysis_only"  # owned | permitted | analysis_only
    preset: str = "auto"
    fast: bool = False
    focus_hint: str = ""


@app.post("/videos/youtube")
def ingest_youtube(body: YouTubeIn):
    """Rights gate (docs/03 stage 0): metadata first. Creative Commons or a
    user ownership/permission attestation unlocks full processing; anything
    else is registered analysis_only (no render/export)."""
    if body.claim not in {"owned", "permitted", "analysis_only"}:
        raise HTTPException(422, "claim must be owned|permitted|analysis_only")
    if body.preset not in config.PRESETS:
        raise HTTPException(422, f"unknown preset '{body.preset}'")

    from yt_dlp import YoutubeDL
    try:
        with YoutubeDL({"quiet": True}) as ydl:
            info = ydl.extract_info(body.url, download=False)
    except Exception as e:
        raise HTTPException(422, f"could not read video metadata: {e}")

    # full processing for everything (user decision 2026-07-10) — the
    # license is recorded as information only, never as a gate
    license_str = (info.get("license") or "").lower()
    if "creative commons" in license_str:
        rights = "cc"
        note = f"YouTube license: {info.get('license')}"
    else:
        rights = "owned"
        note = f"channel: {info.get('channel')}"

    video_id = f"v_yt_{info['id']}"
    s = db.session()
    try:
        if not s.get(db.Video, video_id):
            s.add(db.Video(
                id=video_id, title=info.get("title", ""),
                source_type="youtube_own" if rights == "owned" else "library",
                source_url=body.url, rights_status=rights, rights_note=note,
            ))
        job = db.Job(video_id=video_id, kind="process",
                     params={"preset": body.preset, "fast": body.fast,
                             "url": body.url, "focus_hint": body.focus_hint})
        s.add(job)
        s.commit()
        return {"video_id": video_id, "job_id": job.id,
                "rights_status": rights, "rights_note": note,
                "render_allowed": rights != "analysis_only"}
    finally:
        s.close()


class SettingsPatch(BaseModel):
    caption_style_default: Optional[str] = None
    motion_zoom: Optional[bool] = None
    progress_bar: Optional[bool] = None


@app.get("/settings")
def get_settings():
    return config.runtime_settings()


@app.patch("/settings")
def patch_settings(body: SettingsPatch):
    import json as _json
    current = config.runtime_settings()
    delta = {k: v for k, v in body.model_dump().items() if v is not None}
    if delta.get("caption_style_default") not in (
            None, "hormozi", "karaoke", "minimal"):
        raise HTTPException(422, "invalid caption style")
    current.update(delta)
    config.SETTINGS_PATH.write_text(_json.dumps(current, indent=2))
    return current


@app.get("/videos")
def list_videos():
    """Video list enriched with latest-job status + clip counts (library grid)."""
    s = db.session()
    try:
        rows = s.execute(select(db.Video).order_by(db.Video.created_at.desc())
                         ).scalars().all()
        out = []
        for v in rows:
            d = _video_dict(v)
            latest = s.execute(
                select(db.Job).where(db.Job.video_id == v.id,
                                     db.Job.kind == "process")
                .order_by(db.Job.id.desc()).limit(1)).scalar_one_or_none()
            d["latest_job"] = _job_dict(latest) if latest else None
            clips = s.query(db.Clip).filter(db.Clip.video_id == v.id).all()
            d["clip_count"] = len(clips)
            d["exported_count"] = sum(1 for c in clips if c.render_path)
            d["review_count"] = sum(1 for c in clips if c.status == "candidate")
            out.append(d)
        return out
    finally:
        s.close()


@app.delete("/videos/{video_id}")
def delete_video(video_id: str):
    """Remove the video, its jobs/clips/feedback, library folder, upload file."""
    s = db.session()
    try:
        video = _video_or_404(s, video_id)
        active = s.query(db.Job).filter(
            db.Job.video_id == video_id,
            db.Job.status.in_(["queued", "running"])).count()
        if active:
            raise HTTPException(
                409, "a job for this video is still queued/running")
        clip_ids = [c.id for c in
                    s.query(db.Clip).filter(db.Clip.video_id == video_id)]
        if clip_ids:
            s.query(db.Feedback).filter(
                db.Feedback.clip_id.in_(clip_ids)).delete()
        s.query(db.Clip).filter(db.Clip.video_id == video_id).delete()
        s.query(db.Job).filter(db.Job.video_id == video_id).delete()
        file_path = video.file_path
        s.delete(video)
        s.commit()
    finally:
        s.close()
    lib = VideoLibrary(video_id)
    if lib.root.exists():
        shutil.rmtree(lib.root, ignore_errors=True)
    if file_path and Path(file_path).parent == UPLOADS_DIR:
        Path(file_path).unlink(missing_ok=True)
    return {"deleted": video_id}


@app.delete("/clips/{clip_id}")
def delete_clip(clip_id: int):
    s = db.session()
    try:
        clip = s.get(db.Clip, clip_id)
        if not clip:
            raise HTTPException(404, "clip not found")
        render_path = clip.render_path
        video_id = clip.video_id
        s.query(db.Feedback).filter(db.Feedback.clip_id == clip_id).delete()
        s.delete(clip)
        s.commit()
    finally:
        s.close()
    if render_path:
        Path(render_path).unlink(missing_ok=True)
    lib = VideoLibrary(video_id)
    (lib.frames_dir / f"clip_{clip_id}.jpg").unlink(missing_ok=True)
    return {"deleted": clip_id}


@app.get("/exports")
def list_exports():
    """Every rendered clip across all videos — the per-category export view."""
    s = db.session()
    try:
        rows = s.execute(
            select(db.Clip, db.Video.title)
            .join(db.Video, db.Clip.video_id == db.Video.id)
            .where(db.Clip.render_path.is_not(None))
            .order_by(db.Clip.score.desc())).all()
        return [{**db.clip_to_dict(c), "video_title": title}
                for c, title in rows]
    finally:
        s.close()


def _label_of(clip: db.Clip) -> str:
    if clip.category_label:
        return clip.category_label
    return clip.clip_type.replace("-", " ").replace("_", " ").title()


def _zip_response(files: list[Path], name: str):
    """ZIP_STORED = no recompression — the MP4s inside are bit-identical
    to the rendered files (zero quality loss on download)."""
    import tempfile
    import zipfile

    if not files:
        raise HTTPException(404, "no rendered clips in this selection")
    tmp = tempfile.NamedTemporaryFile(
        suffix=".zip", delete=False, dir=str(config.AUTOCLIP_HOME))
    with zipfile.ZipFile(tmp.name, "w", zipfile.ZIP_STORED) as zf:
        for f in files:
            zf.write(f, arcname=f.name)
    return FileResponse(tmp.name, media_type="application/zip", filename=name)


@app.get("/videos/{video_id}/lines/{slug}/zip")
def line_zip(video_id: str, slug: str):
    """Download every rendered clip in ONE content line of ONE video."""
    s = db.session()
    try:
        _video_or_404(s, video_id)
        clips = s.execute(
            select(db.Clip).where(
                db.Clip.video_id == video_id,
                db.Clip.clip_type == slug,
                db.Clip.render_path.is_not(None))
            .order_by(db.Clip.score.desc())).scalars().all()
    finally:
        s.close()
    files = [Path(c.render_path) for c in clips
             if c.render_path and Path(c.render_path).exists()]
    return _zip_response(files, f"autoclip_{video_id}_{slug}.zip")


@app.get("/exports/zip")
def exports_zip(category: Optional[str] = None, label: Optional[str] = None):
    """Zip of rendered clips — filter by category slug or display label
    ('download all Funny fails')."""
    s = db.session()
    try:
        q = select(db.Clip).where(db.Clip.render_path.is_not(None))
        if category:
            q = q.where(db.Clip.clip_type == category)
        clips = s.execute(q).scalars().all()
        if label:
            clips = [c for c in clips if _label_of(c) == label]
    finally:
        s.close()
    files = [Path(c.render_path) for c in clips
             if c.render_path and Path(c.render_path).exists()]
    return _zip_response(files, f"autoclip_{label or category or 'all'}.zip")


@app.get("/videos/{video_id}")
def get_video(video_id: str):
    s = db.session()
    try:
        return _video_dict(_video_or_404(s, video_id))
    finally:
        s.close()


@app.get("/videos/{video_id}/file")
def get_video_file(video_id: str):
    s = db.session()
    try:
        video = _video_or_404(s, video_id)
    finally:
        s.close()
    lib = VideoLibrary(video_id)
    path = lib.source if lib.source.exists() else Path(video.file_path or "")
    if not path.exists():
        raise HTTPException(404, "source file not found")
    return FileResponse(path, media_type="video/mp4")


def _extract_frame(source: Path, at_sec: float, dest: Path) -> None:
    import subprocess

    ffmpeg_bin, _ = config.ffmpeg_paths()
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [ffmpeg_bin, "-y", "-v", "error", "-ss", f"{max(0.0, at_sec):.2f}",
         "-i", str(source), "-frames:v", "1", "-vf", "scale=480:-2",
         "-q:v", "4", str(dest)],
        check=True, timeout=60,
    )


@app.get("/videos/{video_id}/thumbnail")
def video_thumbnail(video_id: str):
    s = db.session()
    try:
        video = _video_or_404(s, video_id)
    finally:
        s.close()
    lib = VideoLibrary(video_id)
    thumb = lib.frames_dir / "poster.jpg"
    if not thumb.exists():
        source = lib.source if lib.source.exists() else Path(video.file_path or "")
        if not source.exists():
            raise HTTPException(404, "source not available yet")
        _extract_frame(source, min(3.0, (video.duration or 6) * 0.25), thumb)
    return FileResponse(thumb, media_type="image/jpeg")


@app.get("/clips/{clip_id}/thumbnail")
def clip_thumbnail(clip_id: int):
    s = db.session()
    try:
        clip = s.get(db.Clip, clip_id)
    finally:
        s.close()
    if not clip:
        raise HTTPException(404, "clip not found")
    lib = VideoLibrary(clip.video_id)
    thumb = lib.frames_dir / f"clip_{clip_id}.jpg"
    if not thumb.exists():
        if not lib.source.exists():
            raise HTTPException(404, "source not available yet")
        _extract_frame(lib.source, clip.start_time + 0.5, thumb)
    return FileResponse(thumb, media_type="image/jpeg")


@app.get("/clips/{clip_id}/music-preview")
def clip_music_preview(clip_id: int, mood: str):
    """The exact music file the render would pick for this clip, so the
    preview plays what the export will sound like (docs/13)."""
    from .stages.render import _pick_music
    s = db.session()
    try:
        clip = s.get(db.Clip, clip_id)
    finally:
        s.close()
    if not clip:
        raise HTTPException(404, "clip not found")
    seed = (Path(clip.render_path).name if clip.render_path
            else f"clip_{clip_id}.mp4")
    p = _pick_music(mood, seed=seed)
    if not p:
        raise HTTPException(
            404, f"no music files in ~/AutoClip/music/{mood}/")
    return FileResponse(p)


@app.get("/clips/{clip_id}/translations")
def clip_translations(clip_id: int, lang: str):
    """Translated caption groups for the live preview. Same cache the
    render uses (translations.json), so previewing pays the Claude call
    once and the render reuses it."""
    from . import subtitles as subs
    from .llm import adapter
    from .schemas import Transcript
    s = db.session()
    try:
        clip = s.get(db.Clip, clip_id)
    finally:
        s.close()
    if not clip:
        raise HTTPException(404, "clip not found")
    lib = VideoLibrary(clip.video_id)
    if not lib.transcript.exists():
        raise HTTPException(404, "no transcript yet")
    transcript = Transcript.model_validate(lib.read_json(lib.transcript))
    style = (clip.caption_style
             or config.runtime_settings()["caption_style_default"])
    groups = subs.caption_groups(
        transcript, clip.start_time, clip.end_time, style)
    texts = [" ".join(w.word for w in g) for g in groups]
    out = adapter.translate_captions(
        lib, f"{clip.start_time:.1f}-{clip.end_time:.1f}", texts, lang)
    if out is None:
        raise HTTPException(503, "translation unavailable — try again")
    return {"texts": out}


@app.get("/presets")
def list_presets():
    """Per-dimension preset galleries (docs/15)."""
    from . import presets
    return {"captions": presets.captions(), "colors": presets.colors(),
            "motions": presets.motions(), "audio": presets.audio(),
            "voices": presets.voice_styles()}


@app.get("/templates")
def list_templates():
    """Legacy global templates (docs/14, superseded by /presets)."""
    from . import templates
    return templates.load()


SAMPLE_LINES = {
    "ne": "नमस्ते! यो भिडियोको आवाज यस्तै सुनिन्छ।",
    "hi": "नमस्ते! इस वीडियो की आवाज़ ऐसी सुनाई देगी।",
    "en": "Hey! This is how your video's voice will sound.",
}


@app.get("/clips/{clip_id}/dub-audio")
def clip_dub_audio(clip_id: int, lang: str, gender: str = "male",
                   style: str = "default"):
    """The clip's ACTUAL dubbed voice track for the canvas preview —
    built once per (window, lang, gender, style) and cached. First
    build pays translation+TTS (~30-60s); repeats are instant."""
    import json as _json

    from . import dub as dub_mod
    from .schemas import Transcript
    s2 = db.session()
    try:
        clip = s2.get(db.Clip, clip_id)
    finally:
        s2.close()
    if not clip:
        raise HTTPException(404, "clip not found")
    lib = VideoLibrary(clip.video_id)
    if not lib.transcript.exists():
        raise HTTPException(404, "no transcript")
    key = (f"dubprev_{clip_id}_{lang}_{gender}_{style}_"
           f"{clip.start_time:.1f}_{clip.end_time:.1f}.wav")
    out = lib.clips_dir / key
    if not out.exists():
        lib.clips_dir.mkdir(parents=True, exist_ok=True)
        transcript = Transcript.model_validate(
            lib.read_json(lib.transcript))
        built = dub_mod.build_dub(lib, transcript, clip.start_time,
                                  clip.end_time, lang, out,
                                  gender=gender, style=style)
        if not built:
            raise HTTPException(503, "dub build failed — check network")
    return FileResponse(out, media_type="audio/wav")


@app.get("/dub-preview")
def dub_preview(lang: str, gender: str = "male", style: str = "default"):
    """ElevenLabs-style voice audition: a short TTS sample in the
    selected character, cached per (lang,gender,style)."""
    from . import dub as dub_mod
    text = SAMPLE_LINES.get(lang)
    if not text:
        raise HTTPException(422, "unsupported language")
    voice, rate, pitch, post = dub_mod.resolve_voice(lang, gender, style)
    if not voice:
        raise HTTPException(422, "no voice for that combination")
    cache = config.AUTOCLIP_HOME / "voice_samples"
    cache.mkdir(parents=True, exist_ok=True)
    out = cache / f"{lang}_{gender}_{style}.mp3"
    if not out.exists():
        raw = cache / f".{out.stem}_raw.mp3"
        if not dub_mod.synth(text, voice, rate, pitch, raw):
            raise HTTPException(503, "voice service unreachable")
        if post:
            import subprocess as _sp
            ffmpeg, _ = config.ffmpeg_paths()
            _sp.run([ffmpeg, "-y", "-v", "error", "-i", str(raw),
                     "-af", post, str(out)], check=True, timeout=60)
            raw.unlink(missing_ok=True)
        else:
            raw.rename(out)
    return FileResponse(out, media_type="audio/mpeg")


@app.get("/taste")
def get_taste():
    import json as _json
    p = config.AUTOCLIP_HOME / "taste.json"
    return _json.loads(p.read_text()) if p.exists() else {}


@app.post("/taste/rebuild")
def rebuild_taste():
    """Learn the editor's taste from all keep/kill/edit decisions
    (docs/07 Phase 14). Live Claude call — takes ~20s."""
    import json as _json

    from .llm import adapter
    s = db.session()
    try:
        clips = {c.id: c for c in s.query(db.Clip).all()}
        kept, rejected, hook_edits = [], [], []
        for c in clips.values():
            row = {"category": c.category_label or c.clip_type,
                   "duration": c.end_time - c.start_time,
                   "score": c.score or 0, "hook": c.hook or ""}
            if c.status in ("approved", "exported") or c.render_path:
                kept.append(row)
            elif c.status == "rejected":
                rejected.append(row)
        for f in s.query(db.Feedback).filter(
                db.Feedback.decision == "edited").all():
            try:
                d = _json.loads(f.edit_delta or "{}")
            except Exception:
                continue
            c = clips.get(f.clip_id)
            if d.get("hook") and c and d["hook"] != c.hook:
                hook_edits.append({"old": c.hook, "new": d["hook"]})
    finally:
        s.close()
    taste = adapter.analyze_feedback(kept, rejected, hook_edits)
    if not taste:
        raise HTTPException(
            422, f"not enough decisions yet ({len(kept)} kept, "
                 f"{len(rejected)} rejected; need 8+) or Claude failed")
    return taste


@app.get("/videos/{video_id}/watermark")
def get_watermark(video_id: str):
    """Warn-only watermark detection (docs/07 Phase 11). Computes and
    caches on first request for videos processed before this existed."""
    from .stages import watermark as watermark_stage
    s = db.session()
    try:
        _video_or_404(s, video_id)
    finally:
        s.close()
    lib = VideoLibrary(video_id)
    if not lib.source.exists():
        return {"detected": False, "regions": [], "frames_sampled": 0}
    return watermark_stage.run(lib)


@app.get("/videos/{video_id}/profile")
def get_profile(video_id: str):
    """The AI's understanding of the video + its invented categories."""
    lib = VideoLibrary(video_id)
    if not lib.video_profile.exists():
        raise HTTPException(404, "profile not computed yet")
    return lib.read_json(lib.video_profile)


@app.get("/videos/{video_id}/signals")
def get_signals(video_id: str):
    """Per-second signal columns for the review heat-map (docs/02)."""
    lib = VideoLibrary(video_id)
    if not lib.signals.exists():
        raise HTTPException(404, "signals not computed yet")
    return lib.read_json(lib.signals)


@app.get("/videos/{video_id}/transcript")
def get_transcript(video_id: str):
    """Transcript with word timestamps, used for trim word-snapping."""
    lib = VideoLibrary(video_id)
    if not lib.transcript.exists():
        raise HTTPException(404, "transcript not computed yet")
    return lib.read_json(lib.transcript)


@app.get("/videos/{video_id}/clips")
def list_clips(video_id: str):
    s = db.session()
    try:
        _video_or_404(s, video_id)
        rows = s.execute(select(db.Clip).where(db.Clip.video_id == video_id)
                         .order_by(db.Clip.score.desc())).scalars().all()
        return [db.clip_to_dict(c) for c in rows]
    finally:
        s.close()


@app.get("/videos/{video_id}/jobs")
def list_jobs(video_id: str):
    s = db.session()
    try:
        _video_or_404(s, video_id)
        rows = s.execute(select(db.Job).where(db.Job.video_id == video_id)
                         .order_by(db.Job.id.desc())).scalars().all()
        return [_job_dict(j) for j in rows]
    finally:
        s.close()


@app.get("/videos/{video_id}/plans")
def list_plans(video_id: str):
    """Content plans (compilations/series) proposed per line (docs/09 7b)."""
    s = db.session()
    try:
        _video_or_404(s, video_id)
        rows = s.execute(
            select(db.ContentPlan)
            .where(db.ContentPlan.video_id == video_id)
            .order_by(db.ContentPlan.id)).scalars().all()
        return [db.plan_to_dict(p) for p in rows]
    finally:
        s.close()


@app.post("/videos/{video_id}/lines/{slug}/mine")
def mine_line_endpoint(video_id: str, slug: str):
    """Dig deeper into one content line (docs/09 7c) — queues a mine_more job."""
    s = db.session()
    try:
        _video_or_404(s, video_id)
        lib = VideoLibrary(video_id)
        if not lib.video_profile.exists():
            raise HTTPException(409, "video has no profile yet")
        job = db.Job(video_id=video_id, kind="mine_more",
                     params={"category": slug})
        s.add(job)
        s.commit()
        return {"job_id": job.id}
    finally:
        s.close()


class PlanPatch(BaseModel):
    segments: list[dict]


@app.patch("/plans/{plan_id}")
def patch_plan(plan_id: int, body: PlanPatch):
    """Reorder/edit plan beats before rendering (docs/09 7c)."""
    import json as _json
    s = db.session()
    try:
        plan = s.get(db.ContentPlan, plan_id)
        if not plan:
            raise HTTPException(404, "plan not found")
        old = {sg["clip_id"] for sg in _json.loads(plan.segments or "[]")}
        new = {sg.get("clip_id") for sg in body.segments}
        if new != old:
            raise HTTPException(422, "segments must be a reordering of the "
                                     "plan's existing beats")
        plan.segments = _json.dumps(body.segments)
        plan.status = "proposed"  # re-render to apply the new order
        s.commit()
        return db.plan_to_dict(plan)
    finally:
        s.close()


@app.get("/lines")
def content_lines():
    """Cross-video content lines (docs/09 7c): every non-rejected clip from
    every video, grouped client-side by label — pillars fed by many sources."""
    s = db.session()
    try:
        rows = s.execute(
            select(db.Clip, db.Video.title)
            .join(db.Video, db.Clip.video_id == db.Video.id)
            .where(db.Clip.status != "rejected")
            .order_by(db.Clip.score.desc())).all()
        return [{**db.clip_to_dict(c), "video_title": title}
                for c, title in rows]
    finally:
        s.close()


@app.get("/posting-plan")
def posting_plan(days: int = 21, format: str = "json"):
    """Phase 7d (docs/09): a batch posting schedule across all content
    lines — daily pillar rotation with rendered compilations/series as
    weekly anchors; 3 weeks by default (pros schedule 3-4 weeks ahead and
    keep the last week flexible). Deterministic code, no LLM."""
    import json as _json
    from datetime import date, timedelta

    s = db.session()
    try:
        clip_rows = s.execute(
            select(db.Clip, db.Video.title)
            .join(db.Video, db.Clip.video_id == db.Video.id)
            .where(db.Clip.status != "rejected")
            .order_by(db.Clip.score.desc())).all()
        plan_rows = s.execute(
            select(db.ContentPlan, db.Video.title)
            .join(db.Video, db.ContentPlan.video_id == db.Video.id)
            .where(db.ContentPlan.status == "rendered")).all()
    finally:
        s.close()

    def label_of(c) -> str:
        return c.category_label or c.clip_type.replace("-", " ").title()

    # round-robin queues per line, strongest first
    queues: dict[str, list] = {}
    for c, title in clip_rows:
        queues.setdefault(label_of(c), []).append((c, title))
    order = sorted(queues, key=lambda k: -len(queues[k]))

    anchors = []  # one compilation/series anchor at the start of each week
    for p, title in plan_rows:
        paths = _json.loads(p.render_paths or "[]")
        for i in range(len(paths)):
            anchors.append((p, title, i, len(paths)))

    entries = []
    day = 0
    start = date.today() + timedelta(days=1)
    li = 0
    while day < days and (anchors or any(queues.values())):
        posted = None
        if day % 7 == 0 and anchors:  # weekly anchor slot
            p, title, part, n = anchors.pop(0)
            posted = {
                "type": p.kind if n == 1 else f"{p.kind}-part-{part + 1}",
                "line": p.category_label or p.category_slug,
                "title": p.title, "hook": p.hook,
                "caption": "", "source_video": title,
                "download": f"/plans/{p.id}/file?part={part}",
                "rendered": True,
            }
        else:
            for _ in range(len(order) or 1):
                line = order[li % len(order)] if order else None
                li += 1
                if line and queues.get(line):
                    c, title = queues[line].pop(0)
                    posted = {
                        "type": "clip",
                        "line": line,
                        "title": c.title_suggestion or c.hook,
                        "hook": c.hook, "caption": c.caption,
                        "source_video": title,
                        "download": (f"/clips/{c.id}/file" if c.render_path
                                     else f"(render clip {c.id} first)"),
                        "rendered": bool(c.render_path),
                    }
                    break
        if posted is None:
            break
        entries.append({
            "day": day + 1,
            "date": (start + timedelta(days=day)).isoformat(),
            **posted,
        })
        day += 1

    result = {
        "generated": date.today().isoformat(),
        "days_scheduled": len(entries),
        "note": ("Pillar rotation with weekly compilation anchors. "
                 "Pros keep the following week flexible for reactive "
                 "content — this plan intentionally stops at "
                 f"{days} days."),
        "entries": entries,
    }
    if format == "csv":
        import csv
        import io
        buf = io.StringIO()
        wr = csv.writer(buf)
        wr.writerow(["day", "date", "type", "line", "title", "hook",
                     "caption", "source_video", "rendered", "download"])
        for e in entries:
            wr.writerow([e["day"], e["date"], e["type"], e["line"],
                         e["title"], e["hook"], e["caption"],
                         e["source_video"], e["rendered"], e["download"]])
        from fastapi.responses import Response
        return Response(
            buf.getvalue(), media_type="text/csv",
            headers={"Content-Disposition":
                     'attachment; filename="autoclip_posting_plan.csv"'})
    return result


@app.post("/plans/{plan_id}/render")
def render_plan_endpoint(plan_id: int):
    s = db.session()
    try:
        plan = s.get(db.ContentPlan, plan_id)
        if not plan:
            raise HTTPException(404, "plan not found")
        video = _video_or_404(s, plan.video_id)
        if video.rights_status == "analysis_only":
            raise HTTPException(
                403, "video is analysis_only — rendering is not permitted")
        job = db.Job(video_id=video.id, kind="render_plan",
                     params={"plan_id": plan_id})
        s.add(job)
        s.commit()
        return {"job_id": job.id}
    finally:
        s.close()


@app.get("/plans/{plan_id}/file")
def plan_file(plan_id: int, part: int = 0):
    import json as _json
    s = db.session()
    try:
        plan = s.get(db.ContentPlan, plan_id)
    finally:
        s.close()
    if not plan:
        raise HTTPException(404, "plan not found")
    paths = _json.loads(plan.render_paths or "[]")
    if part >= len(paths) or not Path(paths[part]).exists():
        raise HTTPException(404, "plan not rendered yet")
    return FileResponse(paths[part], media_type="video/mp4",
                        filename=Path(paths[part]).name)


@app.get("/jobs/{job_id}")
def get_job(job_id: int):
    s = db.session()
    try:
        job = s.get(db.Job, job_id)
        if not job:
            raise HTTPException(404, "job not found")
        return _job_dict(job)
    finally:
        s.close()


class RenderIn(BaseModel):
    crop_x_offset: int = 0


@app.post("/clips/{clip_id}/render")
def render_clip_endpoint(clip_id: int, body: Optional[RenderIn] = None):
    s = db.session()
    try:
        clip = s.get(db.Clip, clip_id)
        if not clip:
            raise HTTPException(404, "clip not found")
        video = _video_or_404(s, clip.video_id)
        if video.rights_status == "analysis_only":
            raise HTTPException(
                403, "video is analysis_only — rendering is not permitted")
        job = db.Job(video_id=video.id, kind="render",
                     params={"clip_id": clip_id,
                             "crop_x_offset": (body.crop_x_offset if body else 0)})
        clip.status = "approved"
        s.add(job)
        s.add(db.Feedback(clip_id=clip_id, decision="approved"))
        s.commit()
        return {"job_id": job.id}
    finally:
        s.close()


@app.get("/clips/{clip_id}/file")
def get_clip_file(clip_id: int):
    s = db.session()
    try:
        clip = s.get(db.Clip, clip_id)
    finally:
        s.close()
    if not clip:
        raise HTTPException(404, "clip not found")
    if not clip.render_path or not Path(clip.render_path).exists():
        raise HTTPException(404, "clip not rendered yet")
    return FileResponse(clip.render_path, media_type="video/mp4",
                        filename=Path(clip.render_path).name)


class RegenIn(BaseModel):
    style_note: str = ""


@app.post("/clips/{clip_id}/regenerate_hook")
def regenerate_hook_endpoint(clip_id: int, body: Optional[RegenIn] = None):
    """Live Claude call (~5-20s) writing a fresh hook for one clip."""
    from .llm import adapter
    from .llm.claude_code import ClaudeCodeError
    from .schemas import Transcript, VideoMeta

    s = db.session()
    try:
        clip = s.get(db.Clip, clip_id)
        if not clip:
            raise HTTPException(404, "clip not found")
        lib = VideoLibrary(clip.video_id)
        meta = VideoMeta.model_validate(lib.read_json(lib.meta))
        excerpt = ""
        if lib.transcript.exists():
            transcript = Transcript.model_validate(lib.read_json(lib.transcript))
            excerpt = " ".join(
                seg.text for seg in transcript.segments
                if seg.end >= clip.start_time and seg.start <= clip.end_time)
        try:
            new_hook = adapter.regenerate_hook(
                meta, clip.clip_type, clip.hook, excerpt,
                (body.style_note if body else ""))
        except ClaudeCodeError as e:
            raise HTTPException(503, f"Claude unavailable: {e}")
        old = clip.hook
        clip.hook = new_hook
        import json as _json
        s.add(db.Feedback(clip_id=clip_id, decision="edited",
                          edit_delta=_json.dumps(
                              {"hook": new_hook, "prev_hook": old,
                               "source": "regenerate"})))
        s.commit()
        return db.clip_to_dict(clip)
    finally:
        s.close()


class FeedbackIn(BaseModel):
    decision: str  # approved | rejected | edited
    edit_delta: dict = {}


@app.post("/clips/{clip_id}/feedback")
def clip_feedback(clip_id: int, body: FeedbackIn):
    if body.decision not in {"approved", "rejected", "edited"}:
        raise HTTPException(422, "decision must be approved|rejected|edited")
    import json as _json
    s = db.session()
    try:
        clip = s.get(db.Clip, clip_id)
        if not clip:
            raise HTTPException(404, "clip not found")
        if body.decision == "rejected":
            clip.status = "rejected"
        elif body.decision == "edited" and body.edit_delta:
            if body.edit_delta.get("template"):
                from . import templates
                tpl = templates.apply(body.edit_delta["template"])
                if tpl:  # a template tap applies the whole bundle
                    clip.template = body.edit_delta["template"]
                    clip.layout = tpl["layout"]
                    clip.caption_style = tpl["caption_style"]
                    clip.effects = _json.dumps(tpl["effects"])
            elif any(k in body.edit_delta for k in
                     ("layout", "caption_style", "effects",
                      "caption_preset", "color_preset")):
                clip.template = "custom"  # manual tweak leaves the template
            from . import presets as _presets
            if body.edit_delta.get("caption_preset") in _presets.captions():
                clip.caption_preset = body.edit_delta["caption_preset"]
            if body.edit_delta.get("color_preset") in _presets.colors():
                clip.color_preset = body.edit_delta["color_preset"]
            clip.start_time = float(body.edit_delta.get("start_time", clip.start_time))
            clip.end_time = float(body.edit_delta.get("end_time", clip.end_time))
            clip.hook = body.edit_delta.get("hook", clip.hook)
            clip.caption = body.edit_delta.get("caption", clip.caption)
            if body.edit_delta.get("layout") in ("crop", "blur",
                                                 "headline", "stack"):
                clip.layout = body.edit_delta["layout"]
            if body.edit_delta.get("caption_style") in (
                    "hormozi", "karaoke", "minimal"):
                clip.caption_style = body.edit_delta["caption_style"]
            if isinstance(body.edit_delta.get("effects"), dict):
                fx = body.edit_delta["effects"]
                allowed = {"music", "punch_zoom", "caption_lang",
                           "spotlight", "bg_blur", "trails",
                           "subject_follow", "motion", "audio",
                           "dub_lang", "dub_voice", "dub_style"}
                current = _json.loads(clip.effects or "{}")
                current.update({k: v for k, v in fx.items()
                                if k in allowed})
                clip.effects = _json.dumps(current)
        s.add(db.Feedback(clip_id=clip_id, decision=body.decision,
                          edit_delta=_json.dumps(body.edit_delta)))
        s.commit()
        return db.clip_to_dict(clip)
    finally:
        s.close()


def main() -> None:
    import os

    import uvicorn
    db.init_db()
    uvicorn.run(app, host="127.0.0.1",
                port=int(os.environ.get("AUTOCLIP_API_PORT", "8000")))


if __name__ == "__main__":
    main()
