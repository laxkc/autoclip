"""Stage 7 — the only place the pipeline talks to an LLM (docs/04).

score_candidates(): one batched call, validate, retry once with errors
appended, then fall back to signal-only scores. The pipeline never dies here.
"""

from __future__ import annotations

import logging

from pydantic import ValidationError

from .. import config
from ..library import VideoLibrary
from ..schemas import Candidate, ClipVerdict, LLMScores, VideoMeta
from . import claude_code
from .prompts import build_scoring_prompt

log = logging.getLogger(__name__)


def _signal_only_fallback(candidates: list[Candidate]) -> list[ClipVerdict]:
    # capped at 6.9 so hook-less fallback entries never outrank
    # Claude-scored clips in a mixed list
    max_interest = max((c.interest for c in candidates), default=1.0) or 1.0
    return [
        ClipVerdict(
            id=c.id,
            score=round(6.9 * c.interest / max_interest, 1),
            reason="signal-only fallback",
        )
        for c in candidates
    ]


def _validate(raw: list, candidates: list[Candidate]) -> tuple[list[ClipVerdict], list[str]]:
    expected_ids = {c.id for c in candidates}
    verdicts: dict[int, ClipVerdict] = {}
    errors: list[str] = []
    for item in raw:
        try:
            v = ClipVerdict.model_validate(item)
        except ValidationError as e:
            errors.append(f"invalid entry {item.get('id', '?')}: {e.errors()[:2]}")
            continue
        if v.id not in expected_ids:
            errors.append(f"unknown candidate id {v.id}")
            continue
        verdicts[v.id] = v
    missing = expected_ids - verdicts.keys()
    if missing:
        errors.append(f"missing candidate ids: {sorted(missing)}")
    return list(verdicts.values()), errors


def regenerate_hook(meta: VideoMeta, clip_type: str, current_hook: str,
                    transcript_excerpt: str, style_note: str = "") -> str:
    """One small Claude call for the review UI's ↻ button (docs/04)."""
    excerpt = transcript_excerpt or "(no speech in this clip)"
    prompt = f"""You write scroll-stopping hooks for short-form animal videos.

Video: {meta.title}
Clip type: {clip_type}
What happens (transcript): "{excerpt[:600]}"
Current hook: "{current_hook}"
{f"Style note from the editor: {style_note}" if style_note else ""}

Write ONE new hook, clearly different from the current one. Max 9 words.
Reply with ONLY the hook text — no quotes, no explanation."""
    reply = claude_code.ask(prompt).strip().strip('"').strip()
    hook = reply.splitlines()[0].strip()[:120]
    if not hook:
        raise claude_code.ClaudeCodeError("empty hook reply")
    return hook


def score_candidates(lib: VideoLibrary, meta: VideoMeta,
                     candidates: list[Candidate], preset: str,
                     force: bool = False) -> LLMScores:
    if lib.llm_scores.exists() and not force:
        cached = LLMScores.model_validate(lib.read_json(lib.llm_scores))
        if cached.preset == preset and not cached.fallback:
            return cached

    if not candidates:
        return LLMScores(preset=preset, verdicts=[])

    prompt = build_scoring_prompt(meta, candidates, preset)
    verdicts: list[ClipVerdict] = []
    fallback = False

    for attempt in range(config.CLAUDE_MAX_RETRIES + 1):
        try:
            reply = claude_code.ask(prompt)
            raw = claude_code.extract_json_array(reply)
            verdicts, errors = _validate(raw, candidates)
            if not errors:
                break
            log.warning("scoring attempt %d had issues: %s", attempt + 1, errors)
            prompt = (build_scoring_prompt(meta, candidates, preset)
                      + "\n\nYour previous reply had these problems, fix them:\n"
                      + "\n".join(errors))
        except claude_code.ClaudeCodeError as e:
            log.warning("scoring attempt %d failed: %s", attempt + 1, e)

    scored_ids = {v.id for v in verdicts}
    unscored = [c for c in candidates if c.id not in scored_ids]
    if unscored:
        fallback = not verdicts  # full fallback only if nothing came back
        verdicts += _signal_only_fallback(unscored)

    result = LLMScores(model=config.CLAUDE_MODEL, preset=preset,
                       fallback=fallback, verdicts=verdicts)
    lib.write_model(lib.llm_scores, result)
    return result
