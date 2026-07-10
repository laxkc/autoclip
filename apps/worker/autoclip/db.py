"""SQLite persistence (docs/02 schema). The jobs table IS the queue:
the worker claims the oldest queued row inside a transaction.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Optional

from sqlalchemy import (JSON, Float, ForeignKey, Integer, String, Text,
                        create_engine, select)
from sqlalchemy.orm import (DeclarativeBase, Mapped, Session, mapped_column,
                            sessionmaker)

from . import config

DB_PATH = config.AUTOCLIP_HOME / "autoclip.db"
_engine = None
_SessionLocal: Optional[sessionmaker] = None


class Base(DeclarativeBase):
    pass


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Video(Base):
    __tablename__ = "videos"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    title: Mapped[str] = mapped_column(String, default="")
    source_type: Mapped[str] = mapped_column(String, default="upload")
    source_url: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    file_path: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    duration: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    fps: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    width: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    height: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    rights_status: Mapped[str] = mapped_column(String, default="analysis_only")
    rights_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[str] = mapped_column(String, default=_now)


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    video_id: Mapped[str] = mapped_column(ForeignKey("videos.id"))
    kind: Mapped[str] = mapped_column(String, default="process")  # process | render
    stage: Mapped[str] = mapped_column(String, default="")
    status: Mapped[str] = mapped_column(String, default="queued")
    progress_pct: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str] = mapped_column(Text, default="")
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[str] = mapped_column(String, default=_now)
    started_at: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    finished_at: Mapped[Optional[str]] = mapped_column(String, nullable=True)


class Clip(Base):
    __tablename__ = "clips"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    video_id: Mapped[str] = mapped_column(ForeignKey("videos.id"))
    candidate_id: Mapped[int] = mapped_column(Integer, default=0)
    start_time: Mapped[float] = mapped_column(Float)
    end_time: Mapped[float] = mapped_column(Float)
    clip_type: Mapped[str] = mapped_column(String, default="other")
    category_label: Mapped[str] = mapped_column(String, default="")
    layout: Mapped[str] = mapped_column(String, default="crop")
    caption_style: Mapped[str] = mapped_column(String, default="hormozi")
    effects: Mapped[str] = mapped_column(Text, default="{}")
    template: Mapped[str] = mapped_column(String, default="")
    caption_preset: Mapped[str] = mapped_column(String, default="")
    color_preset: Mapped[str] = mapped_column(String, default="")
    score: Mapped[float] = mapped_column(Float, default=0.0)
    score_breakdown: Mapped[str] = mapped_column(Text, default="{}")
    hook: Mapped[str] = mapped_column(Text, default="")
    caption: Mapped[str] = mapped_column(Text, default="")
    title_suggestion: Mapped[str] = mapped_column(Text, default="")
    reason: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String, default="candidate")
    render_path: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    render_settings: Mapped[str] = mapped_column(Text, default="{}")


class ContentPlan(Base):
    """AI-proposed compilation/series for one content line (docs/09 7b)."""

    __tablename__ = "content_plans"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    video_id: Mapped[str] = mapped_column(ForeignKey("videos.id"))
    category_slug: Mapped[str] = mapped_column(String, default="")
    category_label: Mapped[str] = mapped_column(String, default="")
    kind: Mapped[str] = mapped_column(String, default="compilation")
    title: Mapped[str] = mapped_column(Text, default="")
    hook: Mapped[str] = mapped_column(Text, default="")
    segments: Mapped[str] = mapped_column(Text, default="[]")  # ordered json
    reasoning: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String, default="proposed")
    render_paths: Mapped[str] = mapped_column(Text, default="[]")  # json list
    created_at: Mapped[str] = mapped_column(String, default=_now)


def plan_to_dict(p: ContentPlan) -> dict:
    return {
        "id": p.id, "video_id": p.video_id,
        "category_slug": p.category_slug, "category_label": p.category_label,
        "kind": p.kind, "title": p.title, "hook": p.hook,
        "segments": json.loads(p.segments or "[]"),
        "reasoning": p.reasoning, "status": p.status,
        "render_paths": json.loads(p.render_paths or "[]"),
    }


class Feedback(Base):
    __tablename__ = "feedback"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    clip_id: Mapped[int] = mapped_column(ForeignKey("clips.id"))
    decision: Mapped[str] = mapped_column(String)  # approved | rejected | edited
    edit_delta: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[str] = mapped_column(String, default=_now)


def init_db():
    global _engine, _SessionLocal
    if _engine is None:
        config.AUTOCLIP_HOME.mkdir(parents=True, exist_ok=True)
        _engine = create_engine(
            f"sqlite:///{DB_PATH}",
            connect_args={"check_same_thread": False, "timeout": 30},
        )
        Base.metadata.create_all(_engine)
        _migrate(_engine)
        _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False)
    return _SessionLocal


def _migrate(engine) -> None:
    """Additive column migrations for pre-existing SQLite files —
    create_all() never alters existing tables."""
    from sqlalchemy import text
    with engine.begin() as conn:
        cols = {row[1] for row in
                conn.execute(text("PRAGMA table_info(clips)"))}
        if "category_label" not in cols:
            conn.execute(text(
                "ALTER TABLE clips ADD COLUMN category_label TEXT DEFAULT ''"))
        if "layout" not in cols:
            conn.execute(text(
                "ALTER TABLE clips ADD COLUMN layout TEXT DEFAULT 'crop'"))
        if "caption_style" not in cols:
            conn.execute(text(
                "ALTER TABLE clips ADD COLUMN caption_style TEXT "
                "DEFAULT 'hormozi'"))
        if "caption_preset" not in cols:
            conn.execute(text(
                "ALTER TABLE clips ADD COLUMN caption_preset TEXT DEFAULT ''"))
            conn.execute(text(
                "ALTER TABLE clips ADD COLUMN color_preset TEXT DEFAULT ''"))
        if "template" not in cols:
            conn.execute(text(
                "ALTER TABLE clips ADD COLUMN template TEXT DEFAULT ''"))
        if "effects" not in cols:
            conn.execute(text(
                "ALTER TABLE clips ADD COLUMN effects TEXT DEFAULT '{}'"))


def session() -> Session:
    return init_db()()


def claim_next_job(s: Session) -> Optional[Job]:
    """Atomically claim the oldest queued job (single-worker DB-as-queue)."""
    job = s.execute(
        select(Job).where(Job.status == "queued").order_by(Job.id).limit(1)
    ).scalar_one_or_none()
    if job is None:
        return None
    job.status = "running"
    job.started_at = _now()
    s.commit()
    return job


def clip_to_dict(c: Clip) -> dict:
    return {
        "id": c.id, "video_id": c.video_id, "candidate_id": c.candidate_id,
        "start_time": c.start_time, "end_time": c.end_time,
        "clip_type": c.clip_type, "category_label": c.category_label,
        "layout": c.layout, "caption_style": c.caption_style,
        "effects": json.loads(c.effects or "{}"),
        "template": c.template or "",
        "caption_preset": c.caption_preset or "",
        "color_preset": c.color_preset or "",
        "score": c.score,
        "score_breakdown": json.loads(c.score_breakdown or "{}"),
        "hook": c.hook, "caption": c.caption,
        "title_suggestion": c.title_suggestion, "reason": c.reason,
        "status": c.status, "render_path": c.render_path,
        "render_settings": json.loads(c.render_settings or "{}"),
    }
