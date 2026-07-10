"""Pydantic models mirroring docs/05-schemas.md and the docs/04 LLM contract."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

RightsStatus = Literal["owned", "permitted", "cc", "analysis_only"]


class VideoMeta(BaseModel):
    video_id: str
    title: str
    source_type: Literal["upload", "youtube_own", "library"] = "upload"
    source_url: Optional[str] = None
    rights_status: RightsStatus
    rights_note: str = ""
    duration: float
    fps: float
    width: int
    height: int
    video_codec: str = ""
    created_at: str


class Word(BaseModel):
    word: str
    start: float
    end: float


class TranscriptSegment(BaseModel):
    start: float
    end: float
    text: str
    words: list[Word] = []


class Transcript(BaseModel):
    language: str = ""
    model: str = ""
    segments: list[TranscriptSegment] = []


class Scene(BaseModel):
    start: float
    end: float


class SceneList(BaseModel):
    detector: str = "content"
    threshold: float = 27.0
    scenes: list[Scene] = []


class Signals(BaseModel):
    seconds: int
    columns: dict[str, list[float]]


class Candidate(BaseModel):
    id: int
    start: float
    end: float
    interest: float
    transcript_excerpt: str = ""
    signal_summary: str = ""
    scene_aligned: bool = True
    suggested_category: str = ""  # which content line nominated it (docs/09)


class CandidateList(BaseModel):
    preset: str
    candidates: list[Candidate] = []


class ClipCategory(BaseModel):
    """A content line invented by the profiling pass for THIS video
    (docs/08); quota = how many clips this line should hold (docs/09)."""

    slug: str
    label: str
    description: str = ""
    engagement: str = ""
    quota: int = 0

    @field_validator("slug", mode="before")
    @classmethod
    def _slugify(cls, v: object) -> str:
        import re
        return re.sub(r"[^a-z0-9]+", "-", str(v).lower()).strip("-") or "clip"


class VideoProfile(BaseModel):
    video_kind: str = "video"
    audience: str = ""
    tone: str = ""
    summary: str = ""
    categories: list[ClipCategory] = []
    signal_emphasis: dict[str, float] = {}
    visual_subjects: list[str] = []  # concrete visible subjects for SAM3


class MinedMoment(BaseModel):
    """Semantic-mining nomination: a window the LLM found for one line."""

    start: float
    end: float
    category: str = ""
    note: str = ""


class PlanSegment(BaseModel):
    """One beat of a compilation/series: a sub-window of an existing clip."""

    clip_id: int
    start: float
    end: float
    beat_note: str = ""  # why this beat sits at this position


class PlanProposal(BaseModel):
    """AI-proposed content plan for one line (docs/09 Phase 7b)."""

    category: str
    kind: Literal["compilation", "series"] = "compilation"
    title: str = ""
    hook: str = ""
    segments: list[PlanSegment] = []
    reasoning: str = ""


class TrimSuggestion(BaseModel):
    """Offsets outside ±5s are clamped, not rejected (docs/04) — an
    over-eager trim from Claude must not cost a clip its verdict."""

    start_offset: float = 0.0
    end_offset: float = 0.0

    @field_validator("start_offset", "end_offset", mode="before")
    @classmethod
    def _clamp(cls, v: object) -> float:
        try:
            f = float(v)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return 0.0
        return max(-5.0, min(5.0, f))


class ScoreBreakdown(BaseModel):
    hook: int = Field(ge=0, le=10)
    action: int = Field(ge=0, le=10)
    emotion: int = Field(ge=0, le=10)
    clarity: int = Field(ge=0, le=10)
    loop_potential: int = Field(ge=0, le=10)


class ClipVerdict(BaseModel):
    id: int
    score: float = Field(ge=0, le=10)
    breakdown: Optional[ScoreBreakdown] = None
    clip_type: str = "other"     # category slug (dynamic in auto mode)
    clip_label: str = ""         # human label from the video profile
    layout: str = "crop"         # crop | blur | headline | stack (docs/11)

    @field_validator("layout", mode="before")
    @classmethod
    def _valid_layout(cls, v: object) -> str:
        return v if v in ("crop", "blur", "headline", "stack") else "crop"
    hook: str = ""
    caption: str = ""
    title_suggestion: str = ""
    reason: str = ""
    suggested_trim: TrimSuggestion = TrimSuggestion()


class LLMScores(BaseModel):
    backend: str = "claude-code"
    model: str = ""
    preset: str = ""
    fallback: bool = False
    verdicts: list[ClipVerdict] = []
