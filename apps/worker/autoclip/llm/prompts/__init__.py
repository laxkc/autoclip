"""Prompt construction: video profiling (docs/08) + candidate scoring.

Legacy preset rubrics (docs/06) remain for the CLI preset path; the default
auto path scores against categories the profiling pass invented.
"""

from __future__ import annotations

import json
from typing import Optional

from ...schemas import Candidate, VideoMeta, VideoProfile

PROFILE_EXAMPLE = {
    "video_kind": "podcast interview",
    "audience": "startup founders and tech workers",
    "tone": "casual, opinionated, occasionally heated",
    "summary": "Two hosts debate AI hiring with personal war stories.",
    "categories": [
        {
            "slug": "hot-takes",
            "label": "Hot takes",
            "description": "a contrarian claim stated confidently in one breath",
            "engagement": "viewers comment to agree or fight — high shares",
        },
        {
            "slug": "war-stories",
            "label": "War stories",
            "description": "a personal anecdote with a twist or painful lesson",
            "engagement": "story arcs hold retention to the end",
        },
    ],
    "signal_emphasis": {"speech_density": 0.9, "audio_spike": 0.5, "motion": 0.2},
    "visual_subjects": ["host", "guest", "laptop"],
}


def build_profile_prompt(meta: VideoMeta, transcript_sample: str,
                         signal_stats: str, focus_hint: str = "") -> str:
    return f"""You are a short-form content strategist. Study this video's context, then invent the clip categories that would perform best from it on TikTok/Reels/Shorts.

VIDEO
title: {meta.title}
duration: {meta.duration:.0f}s
signal character: {signal_stats}

TRANSCRIPT SAMPLE (evenly spaced excerpts; may be empty for no-speech videos)
{transcript_sample or "(no speech)"}

{f"EDITOR'S FOCUS HINT: {focus_hint}" if focus_hint else ""}

TASK
1. Identify what kind of video this is, who watches it, and its tone.
2. Invent 3-6 clip categories FOR THIS VIDEO. Think like a viewer scrolling:
   what would make them stop, watch to the end, share, or comment? Each
   category is a distinct content line the editor can post repeatedly.
   Category labels must be short, concrete, and enticing — not generic
   taxonomy. Only include categories this video can actually supply.
3. Rate which detection signals matter for finding these moments
   (0.0-1.0 each): motion, audio_spike, audio_energy, speech_density,
   scene_change, subject_presence.
4. List 2-5 visual_subjects: the concrete things VISIBLE in this video
   (short noun phrases a vision model can find: "duckling", "bear cub",
   "person", "frying pan"). Base them on the title and transcript.

OUTPUT
Respond with ONLY a JSON object (no prose, no markdown fence) shaped exactly like:
{json.dumps(PROFILE_EXAMPLE, indent=2)}"""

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
    "clip_type": "category-slug-here",
    "clip_label": "Category Label Here",
    "layout": "crop",
    "hook": "This dog's reaction is too funny",
    "caption": "one-sentence platform caption",
    "title_suggestion": "short title",
    "reason": "High motion, clear reaction, short setup",
    "suggested_trim": {"start_offset": -1.5, "end_offset": 0.0},
}


def _fmt(sec: float) -> str:
    return f"{int(sec) // 60:02d}:{int(sec) % 60:02d}"


MINING_EXAMPLE = [
    {"start": 331.0, "end": 358.5, "category": "hot-takes",
     "note": "host claims AI interviews are useless, cites own failed hire"},
]


def build_mining_prompt(meta: VideoMeta, transcript_text: str,
                        profile: VideoProfile) -> str:
    """Per-line semantic mining (docs/09): nominate windows for EVERY
    content line across the WHOLE transcript — depth over highlights."""
    lines = []
    for c in profile.categories:
        lines.append(f"- {c.slug} (target {c.quota or 3} clips): "
                     f"{c.description}")
    return f"""You are a clip miner for a short-form content team. Your job is COVERAGE, not highlights: find EVERY moment in this video that could feed each content line below. Later stages will score and prune — nominate generously (up to ~2x each target).

VIDEO: {meta.title} ({meta.duration:.0f}s, {profile.video_kind})

CONTENT LINES
{chr(10).join(lines)}

FULL TRANSCRIPT (timestamped [m:ss])
{transcript_text}

RULES
- Windows must be 15-60 seconds, self-contained (a viewer needs no prior
  context), and anchored to what is actually said/happening at those times.
- Spread across the whole video — do not cluster on one section.
- Each nomination belongs to exactly one line; use the slugs above.
- note = one short phrase saying what happens (used by the scorer).

OUTPUT
Respond with ONLY a JSON array (no prose, no markdown fence), each element:
{json.dumps(MINING_EXAMPLE[0], indent=2)}"""


def build_mine_line_prompt(meta: VideoMeta, transcript_text: str,
                           profile: VideoProfile, category_slug: str,
                           exclude: list[tuple[float, float]]) -> str:
    """Targeted re-mining for ONE under-filled line (docs/09 7c)."""
    cat = next((c for c in profile.categories if c.slug == category_slug), None)
    desc = f"{cat.label}: {cat.description}" if cat else category_slug
    excl = "\n".join(f"- {s:.0f}s to {e:.0f}s" for s, e in exclude) or "(none)"
    return f"""You are a clip miner digging DEEPER into one content line of this video. Earlier passes already took the obvious moments — find the ones they missed.

VIDEO: {meta.title} ({meta.duration:.0f}s, {profile.video_kind})

TARGET LINE
{category_slug} — {desc}

ALREADY-USED WINDOWS (do NOT nominate anything overlapping these)
{excl}

FULL TRANSCRIPT (timestamped [m:ss])
{transcript_text}

RULES
- Nominate up to 5 windows, 15-60s, self-contained, anchored to the times.
- Second-tier moments are fine — the editor decides; do not invent moments
  that are not in the transcript.

OUTPUT
Respond with ONLY a JSON array (no prose, no markdown fence), each element:
{json.dumps(MINING_EXAMPLE[0], indent=2)}"""


PLAN_EXAMPLE = {
    "category": "danger-and-peril",
    "kind": "compilation",
    "title": "5 closest calls in the wild",
    "hook": "Number 3 shouldn't have survived this",
    "segments": [
        {"clip_id": 41, "start": 1846.0, "end": 1858.0,
         "beat_note": "strongest hook — open on the chase"},
        {"clip_id": 44, "start": 112.5, "end": 124.0,
         "beat_note": "escalation — bigger predator"},
        {"clip_id": 42, "start": 1392.0, "end": 1406.5,
         "beat_note": "payoff + loopable ending"},
    ],
    "reasoning": "escalating stakes, ends on the loopable escape",
}


def build_planning_prompt(profile: VideoProfile,
                          clips_by_line: dict[str, list[dict]]) -> str:
    """Content plans per filled line (docs/09 7b): ordered multi-clip
    compilations or Part-1/2/3 series, built like an editor would."""
    blocks = []
    for slug, clips in clips_by_line.items():
        cat = next((c for c in profile.categories if c.slug == slug), None)
        label = cat.label if cat else slug
        lines = [f"LINE {slug} ({label}) — {len(clips)} clips:"]
        for c in clips:
            lines.append(
                f"  clip_id {c['id']}: {c['start']:.1f}-{c['end']:.1f}s "
                f"score {c['score']:.1f} hook \"{c['hook']}\" — {c['excerpt']}")
        blocks.append("\n".join(lines))

    return f"""You are a short-form video editor assembling finished content from pre-cut clips. Video: {profile.video_kind} for {profile.audience}.

For EACH content line below, propose exactly ONE plan — the strongest format for that material:
- "compilation": one video from 3-5 beats. Order matters: open with the
  strongest hook beat, escalate through the middle, end on the most
  loopable/satisfying beat. Each beat is a SUB-WINDOW of a clip (5-20s,
  within that clip's start/end). Total 30-90 seconds.
- "series": 3 standalone parts posted separately (Part 1/2/3) with a
  consistent hook format across parts; each part is one full clip
  (segment = the whole clip window).

Also write a compilation/series title and a scroll-stopping opening hook
(max 9 words). beat_note explains each beat's position in one phrase.

CLIPS BY LINE
{chr(10).join(blocks)}

OUTPUT
Respond with ONLY a JSON array (no prose, no markdown fence), one plan per
line, each shaped exactly like:
{json.dumps(PLAN_EXAMPLE, indent=2)}"""


def _rubric_block(preset: str, profile: Optional[VideoProfile]) -> tuple[str, str]:
    """(rubric text, allowed clip_type instruction) — dynamic when a profile
    exists (docs/08), legacy preset rubric otherwise (docs/06)."""
    if profile and profile.categories:
        lines = [
            f"VIDEO UNDERSTANDING\nkind: {profile.video_kind} | "
            f"audience: {profile.audience} | tone: {profile.tone}\n"
            f"{profile.summary}\n",
            "CATEGORIES FOR THIS VIDEO (invented for its audience — assign "
            "each candidate the single category it genuinely fits best; do "
            "not force diversity, do not collapse everything into one):",
        ]
        for c in profile.categories:
            lines.append(f"- {c.slug} ({c.label}): {c.description}. "
                         f"Why it engages: {c.engagement}")
        slugs = ", ".join(c.slug for c in profile.categories)
        return "\n".join(lines), (
            f"clip_type must be one of these category slugs: {slugs} — "
            f"or 'other' only as a last resort. Also set clip_label to the "
            f"category's label.")
    return (f"SCORING RUBRIC (preset: {preset})\n{RUBRICS[preset]}\n{ANIMAL_VOCAB}",
            f"clip_type must be one of: {CLIP_TYPES}.")


def _taste_block() -> str:
    """The user's learned taste (docs/07 Phase 14) — injected into
    scoring so future picks match their approve/reject history."""
    import json as _json

    from ... import config as _config
    p = _config.AUTOCLIP_HOME / "taste.json"
    if not p.exists():
        return ""
    try:
        t = _json.loads(p.read_text())
    except Exception:
        return ""
    prefer = "\n".join(f"- {x}" for x in t.get("prefer", [])[:5])
    avoid = "\n".join(f"- {x}" for x in t.get("avoid", [])[:4])
    return (f"""THIS EDITOR'S TASTE (learned from their past decisions — weight it heavily)
they keep:
{prefer}
they kill:
{avoid}
hook style: {t.get("hook_style", "")}

""")


def build_scoring_prompt(meta: VideoMeta, candidates: list[Candidate],
                         preset: str,
                         profile: Optional[VideoProfile] = None) -> str:
    blocks = []
    for c in candidates:
        excerpt = c.transcript_excerpt or "(no speech in this window)"
        hint = (f"\nsuggested line: {c.suggested_category}"
                if c.suggested_category else "")
        blocks.append(
            f"[id {c.id}] {_fmt(c.start)}-{_fmt(c.end)} "
            f"({c.end - c.start:.0f}s)\n"
            f"transcript: \"{excerpt}\"\n"
            f"signals: {c.signal_summary}\n"
            f"scene-aligned: {'yes' if c.scene_aligned else 'no'}{hint}"
        )
    candidate_text = "\n\n".join(blocks)
    rubric, type_instruction = _rubric_block(preset, profile)
    taste = _taste_block()

    return f"""You are an expert short-form video editor. You pick the best moments from long videos to become TikTok/Reels/Shorts clips. You only see text descriptions of candidate windows, never the video itself.

VIDEO CONTEXT
title: {meta.title}
duration: {meta.duration:.0f}s
has speech transcript: {"yes" if candidates and any(c.transcript_excerpt for c in candidates) else "no"}

{taste}{rubric}

CANDIDATES
{candidate_text}

TASK
Score every candidate (all ids exactly once) against its assigned category's own bar. For each, write a scroll-stopping hook (max 9 words), a one-sentence caption, a short title, and a one-sentence reason. {type_instruction} suggested_trim offsets are seconds to shift the window edges (each within -5.0 to +5.0; negative start_offset starts earlier). layout picks the 9:16 framing: "crop" when ONE subject carries the moment (close-ups, single person); "blur" when the WIDE frame matters (sports plays, groups, landscapes — full frame shown with blurred fill); "headline" when the words are the hook (interviews, lectures — big persistent title card); "stack" ONLY for exactly two people in conversation.

OUTPUT
Respond with ONLY a JSON array (no prose, no markdown fence). Each element has exactly this shape:
{json.dumps(OUTPUT_EXAMPLE, indent=2)}"""
