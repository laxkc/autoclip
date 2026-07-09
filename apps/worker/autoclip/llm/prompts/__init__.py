"""Scoring prompt construction. Rubric text per preset mirrors docs/06."""

from __future__ import annotations

import json

from ...schemas import Candidate, VideoMeta

RUBRICS: dict[str, str] = {
    "funny": (
        "Prioritize: surprise, visible reaction, sudden movement, sound spike, "
        "clear payoff within 5 seconds of the hook. A funny clip needs setup of "
        "3 seconds or less. Penalize: moments that need prior context, payoffs "
        "that arrive after 10 seconds."
    ),
    "emotional": (
        "Prioritize: a story arc inside the window (situation, turn, resolution), "
        "mother/child or rescue moments, music or voice emphasis, a clear feeling "
        "the viewer can name instantly. Penalize: arcs cut mid-story, ambiguous "
        "stakes."
    ),
    "educational": (
        "Prioritize: one complete thought — a question answered or a fact "
        "explained start-to-finish inside the window, clear speech, clear "
        "'I didn't know that' value. Penalize: explanations that reference "
        "earlier parts of the video, jargon without payoff."
    ),
    "viral": (
        "Prioritize: first 3 seconds stop the scroll, one strong payoff, a "
        "loopable ending (last moment flows into the first), works with sound "
        "off. Penalize: slow builds, endings that resolve too neatly to re-loop."
    ),
    "best10": (
        "Balanced: pick the most reusable standalone moments across all types "
        "(funny, emotional, educational, action, cute). Label each with its "
        "clip_type."
    ),
    "auto": (
        "MULTI-CATEGORY MODE. The goal is separate content lines per "
        "category, not one ranking. For each candidate: decide which single "
        "category it genuinely fits best (funny_animal_reaction, "
        "emotional_rescue, educational_fact, viral_moment, action, cute, "
        "before_after — use 'other' only as a last resort), then score it "
        "0-10 against THAT category's own bar:\n"
        "- funny: surprise, visible reaction, payoff within 5s\n"
        "- emotional: story arc, mother/child or rescue, nameable feeling\n"
        "- educational: one complete explained thought, clear speech\n"
        "- viral: scroll-stopping first 3s, strong payoff, loopable ending\n"
        "- action: chase, escape, fight, high-speed movement\n"
        "- cute: baby animals, close-ups, endearing behavior\n"
        "- before_after: clear visible transformation inside the window\n"
        "Assign the genuine best fit — do NOT force diversity, but do not "
        "collapse everything into one category either."
    ),
}

ANIMAL_VOCAB = (
    "Signals that matter in this niche: sudden movement, funny reaction, "
    "animal-human interaction, unexpected behavior, cute close-up, sound spike, "
    "crowd reaction, before/after moment, predator/prey tension, mother-child "
    "moment, rare behavior."
)

CLIP_TYPES = ("funny_animal_reaction, emotional_rescue, educational_fact, "
              "viral_moment, action, cute, before_after, other")

OUTPUT_EXAMPLE = {
    "id": 3,
    "score": 8.2,
    "breakdown": {"hook": 8, "action": 9, "emotion": 7, "clarity": 8,
                  "loop_potential": 8},
    "clip_type": "funny_animal_reaction",
    "hook": "This dog's reaction is too funny",
    "caption": "one-sentence platform caption",
    "title_suggestion": "short title",
    "reason": "High motion, clear reaction, short setup",
    "suggested_trim": {"start_offset": -1.5, "end_offset": 0.0},
}


def _fmt(sec: float) -> str:
    return f"{int(sec) // 60:02d}:{int(sec) % 60:02d}"


def build_scoring_prompt(meta: VideoMeta, candidates: list[Candidate],
                         preset: str) -> str:
    blocks = []
    for c in candidates:
        excerpt = c.transcript_excerpt or "(no speech in this window)"
        blocks.append(
            f"[id {c.id}] {_fmt(c.start)}-{_fmt(c.end)} "
            f"({c.end - c.start:.0f}s)\n"
            f"transcript: \"{excerpt}\"\n"
            f"signals: {c.signal_summary}\n"
            f"scene-aligned: {'yes' if c.scene_aligned else 'no'}"
        )
    candidate_text = "\n\n".join(blocks)

    return f"""You are an expert short-form video editor. You pick the best moments from long videos to become TikTok/Reels/Shorts clips. You only see text descriptions of candidate windows, never the video itself.

VIDEO CONTEXT
title: {meta.title}
duration: {meta.duration:.0f}s
has speech transcript: {"yes" if candidates and any(c.transcript_excerpt for c in candidates) else "no"}
niche: animal content

SCORING RUBRIC (preset: {preset})
{RUBRICS[preset]}
{ANIMAL_VOCAB}

CANDIDATES
{candidate_text}

TASK
Score every candidate (all ids exactly once). For each, write a scroll-stopping hook (max 9 words), a one-sentence caption, a short title, and a one-sentence reason. clip_type must be one of: {CLIP_TYPES}. suggested_trim offsets are seconds to shift the window edges (each within -5.0 to +5.0; negative start_offset starts earlier).

OUTPUT
Respond with ONLY a JSON array (no prose, no markdown fence). Each element has exactly this shape:
{json.dumps(OUTPUT_EXAMPLE, indent=2)}"""
