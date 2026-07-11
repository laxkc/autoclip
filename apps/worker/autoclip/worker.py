"""Worker process: polls the jobs table and executes process/render jobs.

Run with: uv run autoclip-worker
Single worker by design — one heavy video job at a time on 16 GB (docs/02).
"""

from __future__ import annotations

import json
import logging
import time
import traceback
from datetime import datetime
from pathlib import Path

from . import config, db, presets
from .library import VideoLibrary
from .llm import adapter
from .schemas import Candidate as CandidateModel, VideoProfile
from .pipeline import apply_trim, run_analysis, select_clips
from .schemas import Candidate, ClipVerdict, Signals, Transcript, VideoMeta
from .stages import render
from .stages.ingest import RightsError

log = logging.getLogger("autoclip.worker")
UPLOADS_DIR = config.AUTOCLIP_HOME / "uploads"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _download_youtube(url: str, video_id: str) -> Path:
    from yt_dlp import YoutubeDL

    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    out = UPLOADS_DIR / f"{video_id}.mp4"
    if out.exists():
        return out
    opts = {
        # full source quality (docs/07): the 9:16 crop takes a ~56%-wide
        # region of a 16:9 frame — a 720p source means upscaling. Fetch
        # the best stream up to 4K so crops stay at/above 1080 wide.
        "format": ("bv*[height<=2160][ext=mp4]+ba[ext=m4a]"
                   "/b[height<=2160]/bv*+ba/b"),
        "merge_output_format": "mp4",
        "outtmpl": str(out),
        "quiet": True,
    }
    with YoutubeDL(opts) as ydl:
        ydl.download([url])
    return out


def default_effects(slug: str, label: str) -> dict:
    """Code heuristic (docs/13): sensible per-line effect defaults —
    action/funny lines get punch zooms; emotional/cute get a music bed
    (only takes effect if the user has files in ~/AutoClip/music/)."""
    text = f"{slug} {label}".lower()
    fx: dict = {"music": "off", "punch_zoom": False}
    if any(w in text for w in ("action", "funny", "chaos", "fail",
                               "peril", "danger", "goal", "clutch")):
        fx["punch_zoom"] = True
        fx["music"] = "upbeat"
    elif any(w in text for w in ("emotional", "cute", "heart", "bond",
                                 "quiet", "story")):
        fx["music"] = "emotional"
    return fx


def _run_process_job(s, job: db.Job) -> None:
    video = s.get(db.Video, job.video_id)
    p = job.params or {}

    if p.get("url") and not video.file_path:
        job.stage = "download"
        s.commit()
        video.file_path = str(_download_youtube(p["url"], video.id))
        s.commit()

    def progress(stage: str, pct: int) -> None:
        if job.stage == stage and job.progress_pct == pct:
            return  # avoid a DB commit per whisper segment
        job.stage = stage
        job.progress_pct = pct
        s.commit()

    result = run_analysis(
        Path(video.file_path), p.get("preset", "auto"),
        video.rights_status, title=video.title or None, video_id=video.id,
        fast=p.get("fast", False), no_llm=p.get("no_llm", False),
        focus_hint=p.get("focus_hint", ""),
        progress=progress,
    )

    meta = result.meta
    video.title = meta.title
    video.duration = meta.duration
    video.fps = meta.fps
    video.width = meta.width
    video.height = meta.height
    s.commit()

    # replace previous candidates for this video (re-runs stay idempotent)
    s.query(db.Clip).filter(db.Clip.video_id == video.id,
                            db.Clip.status == "candidate").delete()
    # approved/exported/rejected clips survive re-runs — don't re-add the
    # same moment as a fresh candidate
    kept = s.query(db.Clip).filter(db.Clip.video_id == video.id).all()

    def overlaps_kept(start: float, end: float) -> bool:
        return any(start < k.end_time and end > k.start_time for k in kept)

    by_id = {c.id: c for c in result.candidates.candidates}
    ranked = select_clips(result.verdicts, p.get("preset", "auto"),
                          profile=result.profile)
    for v in ranked:
        c = by_id[v.id]
        start, end = apply_trim(c, v, meta.duration)
        if overlaps_kept(start, end):
            continue
        d = presets.for_line(v.clip_type, v.clip_label)
        s.add(db.Clip(
            video_id=video.id, candidate_id=c.id,
            start_time=round(start, 2), end_time=round(end, 2),
            clip_type=v.clip_type, category_label=v.clip_label,
            layout=v.layout, score=v.score,
            caption_preset=d["caption_preset"],
            color_preset=d["color_preset"],
            effects=json.dumps(d["effects"]),
            score_breakdown=v.breakdown.model_dump_json() if v.breakdown else "{}",
            hook=v.hook, caption=v.caption,
            title_suggestion=v.title_suggestion, reason=v.reason,
        ))
    s.commit()

    # Phase 7b (docs/09): propose one content plan per filled line
    if result.profile:
        job.stage = "planning"
        s.commit()
        s.query(db.ContentPlan).filter(
            db.ContentPlan.video_id == video.id,
            db.ContentPlan.status == "proposed").delete()
        rows = s.query(db.Clip).filter(
            db.Clip.video_id == video.id,
            db.Clip.status != "rejected").all()
        by_line: dict[str, list[dict]] = {}
        for c in rows:
            if c.clip_type and c.clip_type != "other":
                by_line.setdefault(c.clip_type, []).append({
                    "id": c.id, "start": c.start_time, "end": c.end_time,
                    "score": c.score, "hook": c.hook,
                    "excerpt": (c.caption or c.reason or "")[:120],
                })
        by_line = {k: v for k, v in by_line.items()
                   if len(v) >= config.LINE_MIN_CLIPS}
        labels = {c.slug: c.label for c in result.profile.categories}
        valid_ids = {c.id for c in rows}
        for plan in adapter.plan_content(result.profile, by_line):
            segs = [sg for sg in plan.segments if sg.clip_id in valid_ids]
            if len(segs) < 2:
                continue
            s.add(db.ContentPlan(
                video_id=video.id, category_slug=plan.category,
                category_label=labels.get(plan.category, plan.category),
                kind=plan.kind, title=plan.title, hook=plan.hook,
                segments=json.dumps([sg.model_dump() for sg in segs]),
                reasoning=plan.reasoning,
            ))
        s.commit()


def _run_render_plan_job(s, job: db.Job) -> None:
    plan = s.get(db.ContentPlan, job.params["plan_id"])
    video = s.get(db.Video, plan.video_id)
    if video.rights_status == "analysis_only":
        raise RightsError(
            "video is analysis_only — rendering and export are not permitted")

    lib = VideoLibrary(video.id)
    meta = VideoMeta.model_validate(lib.read_json(lib.meta))
    # DB row is the source of truth for rights; meta.json is a stale
    # point-in-time ingest artifact after policy changes
    meta.rights_status = video.rights_status
    transcript = Transcript.model_validate(lib.read_json(lib.transcript))
    signals = (Signals.model_validate(lib.read_json(lib.signals))
               if lib.signals.exists() else None)
    clips_by_id = {
        c.id: {"start_time": c.start_time, "end_time": c.end_time,
               "hook": c.hook, "layout": c.layout or "crop",
               "caption_style": c.caption_style or "",
               "effects": json.loads(c.effects or "{}")}
        for c in s.query(db.Clip).filter(db.Clip.video_id == video.id)
    }
    job.stage = "render"
    job.progress_pct = 10
    s.commit()

    paths = render.render_plan(lib, meta, transcript,
                               db.plan_to_dict(plan), clips_by_id, signals)
    plan.render_paths = json.dumps(paths)
    plan.status = "rendered"
    s.commit()


def _run_mine_more_job(s, job: db.Job) -> None:
    """Phase 7c (docs/09): dig deeper into ONE under-filled content line —
    targeted nomination -> score -> insert up to 3 new clips."""
    from .pipeline import _full_transcript_text
    from .stages.candidates import (_clamp_window, _excerpt, _loop_score,
                                    _signal_summary)

    video = s.get(db.Video, job.video_id)
    category = job.params["category"]
    lib = VideoLibrary(video.id)
    meta = VideoMeta.model_validate(lib.read_json(lib.meta))
    transcript = Transcript.model_validate(lib.read_json(lib.transcript))
    profile = VideoProfile.model_validate(lib.read_json(lib.video_profile))
    signals = Signals.model_validate(lib.read_json(lib.signals))

    existing = s.query(db.Clip).filter(db.Clip.video_id == video.id).all()
    exclude = [(c.start_time, c.end_time) for c in existing]

    job.stage = "mining"
    job.progress_pct = 20
    s.commit()
    noms = adapter.mine_line(meta, _full_transcript_text(transcript),
                             profile, category, exclude)
    if not noms:
        raise RuntimeError(
            "no additional moments found for this line — the video may be "
            "mined out")

    cands = []
    for i, m in enumerate(noms):
        start, end = _clamp_window(m.start, m.end, meta.duration)
        cands.append(CandidateModel(
            id=i + 1, start=round(start, 2), end=round(end, 2), interest=0.5,
            transcript_excerpt=_excerpt(transcript, start, end),
            signal_summary=(_signal_summary(signals, start, end)
                            + f", loop potential {_loop_score(lib, start, end):.2f}"),
            scene_aligned=False, suggested_category=category,
        ))

    job.stage = "scoring"
    job.progress_pct = 60
    s.commit()
    verdicts = adapter._score_chunk(meta, cands, "auto", profile)
    labels = {c.slug: c.label for c in profile.categories}
    by_id = {c.id: c for c in cands}

    def overlaps_existing(start: float, end: float) -> bool:
        return any(start < e and end > s0 for s0, e in exclude)

    added = 0
    for v in sorted(verdicts, key=lambda x: -x.score):
        if v.score < config.AUTO_MIN_SCORE or added >= 3:
            continue
        c = by_id[v.id]
        start, end = apply_trim(c, v, meta.duration)
        if overlaps_existing(start, end):
            continue
        s.add(db.Clip(
            video_id=video.id, candidate_id=c.id,
            start_time=round(start, 2), end_time=round(end, 2),
            clip_type=v.clip_type,
            category_label=v.clip_label or labels.get(v.clip_type, ""),
            layout=v.layout, score=v.score,
            score_breakdown=v.breakdown.model_dump_json() if v.breakdown else "{}",
            hook=v.hook, caption=v.caption,
            title_suggestion=v.title_suggestion, reason=v.reason,
        ))
        exclude.append((start, end))
        added += 1
    s.commit()
    if not added:
        raise RuntimeError("new moments scored below the quality bar")


def _run_render_job(s, job: db.Job) -> None:
    clip = s.get(db.Clip, job.params["clip_id"])
    video = s.get(db.Video, clip.video_id)
    if video.rights_status == "analysis_only":
        raise RightsError(
            "video is analysis_only — rendering and export are not permitted")

    lib = VideoLibrary(video.id)
    meta = VideoMeta.model_validate(lib.read_json(lib.meta))
    meta.rights_status = video.rights_status  # DB is the source of truth
    transcript = Transcript.model_validate(lib.read_json(lib.transcript))

    # user-set crop wins; else SAM3 subject track; else YOLO median
    crop_x = int(job.params.get("crop_x_offset", 0))
    if crop_x == 0:
        from . import sam3
        cx = sam3.crop_cx(lib, clip.start_time, clip.end_time)
        if cx is not None:
            scale = config.RENDER_HEIGHT / meta.height
            margin = max(0.0, meta.width * scale - config.RENDER_WIDTH)
            crop_x = int(max(-margin / 2,
                             min(margin / 2, (cx - 0.5) * margin)))
    if crop_x == 0 and lib.signals.exists():
        signals = Signals.model_validate(lib.read_json(lib.signals))
        crop_x = render.subject_crop_offset(
            signals, meta, clip.start_time, clip.end_time)
    verdict = ClipVerdict(
        id=clip.candidate_id, score=clip.score, clip_type=clip.clip_type,
        hook=clip.hook, caption=clip.caption,
        title_suggestion=clip.title_suggestion, reason=clip.reason,
    )
    job.stage = "render"
    job.progress_pct = 10
    s.commit()

    path = render.render_clip(
        lib, meta, transcript, verdict,
        clip.start_time, clip.end_time, index=clip.id,
        crop_x_offset=crop_x, layout=clip.layout or "crop",
        caption_style=clip.caption_style or "",
        effects=json.loads(clip.effects or "{}"),
        template=clip.template or "",
        caption_preset=clip.caption_preset or "",
        color_preset=clip.color_preset or "",
    )
    clip.render_path = path
    clip.status = "exported"
    # the sidecar records the layout ACTUALLY used (stack can fall back
    # to blur) — surface it so the UI can tell the user
    rendered_layout = clip.layout or "crop"
    sidecar = Path(path).parent / f"clip_{clip.id:02d}.json"
    if sidecar.exists():
        rendered_layout = json.loads(sidecar.read_text()).get(
            "layout", rendered_layout)
    clip.render_settings = json.dumps(
        {"crop_x_offset": crop_x, "layout_rendered": rendered_layout})
    s.commit()


HANDLERS = {"process": _run_process_job, "render": _run_render_job,
            "render_plan": _run_render_plan_job,
            "mine_more": _run_mine_more_job}


def _recover_orphans() -> None:
    """Requeue jobs left 'running' by a dead worker. Stages are idempotent
    and artifact-cached, so a requeued job resumes where it stopped."""
    s = db.session()
    try:
        orphans = s.query(db.Job).filter(db.Job.status == "running").all()
        for job in orphans:
            log.warning("requeueing orphaned job %s (was at %s %s%%)",
                        job.id, job.stage, job.progress_pct)
            job.status = "queued"
        s.commit()
    finally:
        s.close()


def run_forever(poll_interval: float = 2.0) -> None:
    _recover_orphans()
    log.info("worker started, polling %s", db.DB_PATH)
    while True:
        s = db.session()
        try:
            job = db.claim_next_job(s)
            if job is None:
                time.sleep(poll_interval)
                continue
            log.info("job %s (%s) for video %s", job.id, job.kind, job.video_id)
            try:
                HANDLERS[job.kind](s, job)
                job.status = "done"
                job.progress_pct = 100
            except Exception as e:  # job errors must not kill the worker
                log.error("job %s failed: %s\n%s", job.id, e,
                          traceback.format_exc())
                job.status = "failed"
                job.error = str(e)[:2000]
            job.finished_at = _now()
            s.commit()
        finally:
            s.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    run_forever()


if __name__ == "__main__":
    main()
