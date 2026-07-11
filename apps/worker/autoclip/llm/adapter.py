"""Stage 7 — the only place the pipeline talks to an LLM (docs/04).

score_candidates(): one batched call, validate, retry once with errors
appended, then fall back to signal-only scores. The pipeline never dies here.
"""

from __future__ import annotations

import logging

from pydantic import ValidationError

from .. import config
from ..library import VideoLibrary
from ..schemas import (Candidate, ClipCategory, ClipVerdict, LLMScores,
                       VideoMeta, VideoProfile)
from . import claude_code
from .prompts import build_profile_prompt, build_scoring_prompt

log = logging.getLogger(__name__)

GENERIC_PROFILE = VideoProfile(
    video_kind="video", audience="general short-form viewers",
    summary="profile unavailable — generic categories",
    categories=[
        ClipCategory(slug="highlights", label="Highlights",
                     description="the most attention-grabbing standalone moments",
                     engagement="strong openings retain scrollers"),
        ClipCategory(slug="funny", label="Funny",
                     description="surprising or amusing moments with a payoff",
                     engagement="humor drives shares"),
        ClipCategory(slug="informative", label="Informative",
                     description="a complete interesting thought or fact",
                     engagement="save-worthy value content"),
    ],
)


def _extract_json_object(text: str) -> dict:
    start = text.find("{")
    if start == -1:
        raise claude_code.ClaudeCodeError("no JSON object in reply")
    depth = 0
    in_string = False
    escape = False
    for i in range(start, len(text)):
        ch = text[i]
        if escape:
            escape = False
        elif ch == "\\" and in_string:
            escape = True
        elif ch == '"':
            in_string = not in_string
        elif not in_string:
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    import json
                    return json.loads(text[start:i + 1])
    raise claude_code.ClaudeCodeError("unterminated JSON object in reply")


def profile_video(lib: VideoLibrary, meta: VideoMeta, transcript_sample: str,
                  signal_stats: str, focus_hint: str = "",
                  force: bool = False) -> VideoProfile:
    """Pass 1 (docs/08): understand the video, invent its categories.
    Cached; falls back to GENERIC_PROFILE so the pipeline never dies."""
    if lib.video_profile.exists() and not force:
        cached = VideoProfile.model_validate(lib.read_json(lib.video_profile))
        if cached.categories and cached.summary != GENERIC_PROFILE.summary:
            return cached

    prompt = build_profile_prompt(meta, transcript_sample, signal_stats,
                                  focus_hint)
    for attempt in range(config.CLAUDE_MAX_RETRIES + 1):
        try:
            reply = claude_code.ask(prompt)
            profile = VideoProfile.model_validate(_extract_json_object(reply))
            if not profile.categories:
                raise claude_code.ClaudeCodeError("profile had no categories")
            lib.write_model(lib.video_profile, profile)
            return profile
        except (claude_code.ClaudeCodeError, ValidationError, ValueError) as e:
            log.warning("profile attempt %d failed: %s", attempt + 1, e)
            if attempt < config.CLAUDE_MAX_RETRIES:
                import time
                time.sleep(config.CLAUDE_RETRY_BACKOFF_SEC)
    lib.write_model(lib.video_profile, GENERIC_PROFILE)
    return GENERIC_PROFILE


def mine_moments(lib: VideoLibrary, meta: VideoMeta, transcript_text: str,
                 profile: VideoProfile, force: bool = False) -> list["MinedMoment"]:
    """Phase 7a semantic mining (docs/09): one batched call nominating
    windows for every content line. Empty list on failure or no speech —
    signal mining still provides candidates."""
    from ..schemas import MinedMoment
    from .prompts import build_mining_prompt

    if lib.mined_moments.exists() and not force:
        raw = lib.read_json(lib.mined_moments)
        return [MinedMoment.model_validate(m) for m in raw.get("moments", [])]

    if not transcript_text.strip():
        return []

    slugs = {c.slug for c in profile.categories}
    moments: list[MinedMoment] = []
    for attempt in range(config.CLAUDE_MAX_RETRIES + 1):
        try:
            reply = claude_code.ask(
                build_mining_prompt(meta, transcript_text, profile))
            raw = claude_code.extract_json_array(reply)
            for item in raw:
                try:
                    m = MinedMoment.model_validate(item)
                except ValidationError:
                    continue
                if (m.category in slugs and 0 <= m.start < m.end
                        and m.end <= meta.duration + 5):
                    moments.append(m)
            if moments:
                break
        except claude_code.ClaudeCodeError as e:
            log.warning("mining attempt %d failed: %s", attempt + 1, e)
            if attempt < config.CLAUDE_MAX_RETRIES:
                import time
                time.sleep(config.CLAUDE_RETRY_BACKOFF_SEC)

    import json
    lib.mined_moments.write_text(json.dumps(
        {"moments": [m.model_dump() for m in moments]}, indent=2))
    return moments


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


LANG_NAMES = {"ne": "Nepali", "en": "English",
              "es": "Spanish", "fr": "French", "de": "German",
              "pt": "Portuguese", "hi": "Hindi", "ja": "Japanese"}


def translate_captions(lib: VideoLibrary, key: str, texts: list[str],
                       lang: str) -> "list[str] | None":
    """Batch-translate caption groups for one clip (docs/13), cached in
    translations.json. Returns None on failure — render falls back to the
    original language."""
    import json

    cache_path = lib.root / "translations.json"
    cache = (json.loads(cache_path.read_text())
             if cache_path.exists() else {})
    ck = f"{key}|{lang}"
    if ck in cache:
        return cache[ck]
    if not texts:
        return []

    numbered = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(texts))
    prompt = f"""Translate these short-form video caption fragments to {LANG_NAMES.get(lang, lang)}. They are consecutive fragments of ONE spoken passage — keep continuity, keep each translation roughly as short as its source (they appear on screen one at a time), keep names/numbers as-is.

FRAGMENTS
{numbered}

OUTPUT
Respond with ONLY a JSON array of {len(texts)} translated strings, same order."""
    for attempt in range(config.CLAUDE_MAX_RETRIES + 1):
        try:
            reply = claude_code.ask(prompt)
            out = claude_code.extract_json_array(reply)
            if len(out) >= len(texts) * 0.8:
                result = [str(x) for x in out[:len(texts)]]
                cache[ck] = result
                cache_path.write_text(json.dumps(cache, indent=2))
                return result
        except claude_code.ClaudeCodeError as e:
            log.warning("translate attempt %d failed: %s", attempt + 1, e)
    return None


def regenerate_hook(meta: VideoMeta, clip_type: str, current_hook: str,
                    transcript_excerpt: str, style_note: str = "") -> str:
    """One small Claude call for the review UI's ↻ button (docs/04)."""
    excerpt = transcript_excerpt or "(no speech in this clip)"
    prompt = f"""You write scroll-stopping hooks for short-form video clips.

Video: {meta.title}
Clip category: {clip_type}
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


def describe_keyframes(lib: VideoLibrary, meta: VideoMeta,
                       candidates: list[Candidate]) -> dict[str, str]:
    """One-line visual description of each candidate's midpoint frame —
    the semantic layer for silent footage (tracks say WHERE, this says
    WHAT). Batched, cached in keyframes.json; failures leave gaps."""
    import subprocess

    cache_path = lib.root / "keyframes.json"
    cache: dict[str, str] = (
        __import__("json").loads(cache_path.read_text())
        if cache_path.exists() else {})

    todo = []
    for c in candidates:
        key = f"{c.start:.1f}-{c.end:.1f}"
        if key in cache:
            continue
        frame = lib.frames_dir / f"kf_{key}.jpg"
        if not frame.exists():
            ffmpeg_bin, _ = config.ffmpeg_paths()
            mid = (c.start + c.end) / 2
            try:
                subprocess.run(
                    [ffmpeg_bin, "-y", "-v", "error", "-ss", f"{mid:.2f}",
                     "-i", str(lib.source), "-frames:v", "1",
                     "-vf", "scale=640:-2", "-q:v", "5", str(frame)],
                    check=True, timeout=60)
            except (subprocess.SubprocessError, OSError):
                continue
        todo.append((key, frame))

    batch = 8
    for i in range(0, len(todo), batch):
        chunk = todo[i:i + batch]
        listing = "\n".join(f"{n + 1}. {p}" for n, (_, p) in enumerate(chunk))
        prompt = f"""These are frames from "{meta.title}". Read each image file, then describe each in ONE short sentence: what is happening, who/what is visible, any action. Be concrete; no speculation beyond the frame.

FILES
{listing}

OUTPUT
Respond with ONLY a JSON array of {len(chunk)} strings, in the same order."""
        try:
            reply = claude_code.ask(prompt, allow_read=True,
                                    max_turns=len(chunk) + 4)
            descs = claude_code.extract_json_array(reply)
            for (key, _), desc in zip(chunk, descs):
                if isinstance(desc, str) and desc.strip():
                    cache[key] = desc.strip()[:300]
        except claude_code.ClaudeCodeError as e:
            log.warning("keyframe batch failed: %s", e)
    cache_path.write_text(__import__("json").dumps(cache, indent=2))
    return cache


def mine_line(meta: VideoMeta, transcript_text: str, profile: VideoProfile,
              category_slug: str,
              exclude: list[tuple[float, float]]) -> list["MinedMoment"]:
    """Targeted re-mining of one line (docs/09 7c). Not cached — each click
    digs again. Nominations overlapping excluded windows are dropped."""
    from ..schemas import MinedMoment
    from .prompts import build_mine_line_prompt

    if not transcript_text.strip():
        return []
    prompt = build_mine_line_prompt(meta, transcript_text, profile,
                                    category_slug, exclude)
    for attempt in range(config.CLAUDE_MAX_RETRIES + 1):
        try:
            reply = claude_code.ask(prompt)
            raw = claude_code.extract_json_array(reply)
            moments = []
            for item in raw:
                try:
                    m = MinedMoment.model_validate(item)
                except ValidationError:
                    continue
                m.category = category_slug
                if not (0 <= m.start < m.end <= meta.duration + 5):
                    continue
                # drop only when substantially overlapping an existing clip
                # (adjacent or grazing windows are legitimate new moments)
                if any(min(e, m.end) - max(s, m.start)
                       > 0.3 * (m.end - m.start) for s, e in exclude):
                    continue
                moments.append(m)
            return moments
        except claude_code.ClaudeCodeError as e:
            log.warning("mine_line attempt %d failed: %s", attempt + 1, e)
            if attempt < config.CLAUDE_MAX_RETRIES:
                import time
                time.sleep(config.CLAUDE_RETRY_BACKOFF_SEC)
    return []


def plan_content(profile: VideoProfile,
                 clips_by_line: dict[str, list[dict]]) -> list["PlanProposal"]:
    """Phase 7b (docs/09): one call proposing a compilation or series per
    filled line. Segment windows are validated/clamped against their clips
    by the caller. Empty list on failure — singles still exist."""
    from ..schemas import PlanProposal
    from .prompts import build_planning_prompt

    if not clips_by_line:
        return []
    prompt = build_planning_prompt(profile, clips_by_line)
    for attempt in range(config.CLAUDE_MAX_RETRIES + 1):
        try:
            reply = claude_code.ask(prompt)
            raw = claude_code.extract_json_array(reply)
            plans = []
            for item in raw:
                try:
                    plans.append(PlanProposal.model_validate(item))
                except ValidationError as e:
                    log.warning("invalid plan skipped: %s", e.errors()[:2])
            if plans:
                return plans
        except claude_code.ClaudeCodeError as e:
            log.warning("planning attempt %d failed: %s", attempt + 1, e)
            if attempt < config.CLAUDE_MAX_RETRIES:
                import time
                time.sleep(config.CLAUDE_RETRY_BACKOFF_SEC)
    return []


def _score_chunk(meta: VideoMeta, chunk: list[Candidate], preset: str,
                 profile: "VideoProfile | None") -> list[ClipVerdict]:
    """One scoring call over a bounded batch, with validation + retries."""
    prompt = build_scoring_prompt(meta, chunk, preset, profile)
    verdicts: list[ClipVerdict] = []
    for attempt in range(config.CLAUDE_MAX_RETRIES + 1):
        try:
            reply = claude_code.ask(prompt)
            raw = claude_code.extract_json_array(reply)
            verdicts, errors = _validate(raw, chunk)
            if not errors:
                break
            log.warning("scoring attempt %d had issues: %s", attempt + 1, errors)
            prompt = (build_scoring_prompt(meta, chunk, preset, profile)
                      + "\n\nYour previous reply had these problems, fix them:\n"
                      + "\n".join(errors))
        except claude_code.ClaudeCodeError as e:
            log.warning("scoring attempt %d failed: %s", attempt + 1, e)
            if attempt < config.CLAUDE_MAX_RETRIES:
                import time
                time.sleep(config.CLAUDE_RETRY_BACKOFF_SEC)
    return verdicts


def score_candidates(lib: VideoLibrary, meta: VideoMeta,
                     candidates: list[Candidate], preset: str,
                     profile: "VideoProfile | None" = None,
                     force: bool = False) -> LLMScores:
    if lib.llm_scores.exists() and not force:
        cached = LLMScores.model_validate(lib.read_json(lib.llm_scores))
        if cached.preset == preset and not cached.fallback:
            return cached

    if not candidates:
        return LLMScores(preset=preset, verdicts=[])

    # chunked scoring (docs/09): 40 verdicts in one call exceeds timeouts;
    # a failed chunk costs only that chunk, not the whole video
    verdicts: list[ClipVerdict] = []
    size = config.SCORING_BATCH_SIZE
    for i in range(0, len(candidates), size):
        verdicts += _score_chunk(meta, candidates[i:i + size], preset, profile)

    scored_ids = {v.id for v in verdicts}
    unscored = [c for c in candidates if c.id not in scored_ids]
    fallback = False
    if unscored:
        fallback = not verdicts  # full fallback only if nothing came back
        verdicts += _signal_only_fallback(unscored)

    result = LLMScores(model=config.CLAUDE_MODEL, preset=preset,
                       fallback=fallback, verdicts=verdicts)
    lib.write_model(lib.llm_scores, result)
    return result


def translate_dub(lib: VideoLibrary, key: str, texts: list[str],
                  lang: str) -> "list[str] | None":
    """Dub-specific TRANSCREATION (docs/15): natural spoken language a
    native speaker would actually say — not the caption path's literal,
    length-matched translation. Cached separately in translations.json."""
    import json

    cache_path = lib.root / "translations.json"
    cache = (json.loads(cache_path.read_text())
             if cache_path.exists() else {})
    ck = f"{key}|dubv2|{lang}"
    if ck in cache:
        return cache[ck]
    if not texts:
        return []

    numbered = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(texts))
    lang_name = LANG_NAMES.get(lang, lang)
    prompt = f"""You are dubbing a short-form video into {lang_name}. These are consecutive spoken lines from ONE passage. LOCALIZE them — write what a native {lang_name} speaker would naturally SAY out loud, not a literal translation:
- conversational, idiomatic, natural spoken rhythm — it must sound like a real person talking
- prioritize the MEANING and flow; restructure sentences freely when the literal form would sound odd
- each line must be speakable in roughly the same time as its source line
- keep names and numbers as-is

LINES
{numbered}

OUTPUT
Respond with ONLY a JSON array of {len(texts)} strings, same order."""
    for attempt in range(config.CLAUDE_MAX_RETRIES + 1):
        try:
            reply = claude_code.ask(prompt)
            out = claude_code.extract_json_array(reply)
            if len(out) >= len(texts) * 0.8:
                result = [str(x) for x in out[:len(texts)]]
                cache[ck] = result
                cache_path.write_text(json.dumps(cache, indent=2))
                return result
        except claude_code.ClaudeCodeError as e:
            log.warning("dub translate attempt %d failed: %s",
                        attempt + 1, e)
            if attempt < config.CLAUDE_MAX_RETRIES:
                import time
                time.sleep(config.CLAUDE_RETRY_BACKOFF_SEC)
    return None


def analyze_feedback(kept: list[dict], rejected: list[dict],
                     hook_edits: list[dict]) -> "dict | None":
    """Learn the user's taste from their keep/kill/edit history (docs/07
    Phase 14). Returns {prefer, avoid, hook_style} and caches to
    ~/AutoClip/taste.json; scoring + hook prompts inject it."""
    import json

    if len(kept) + len(rejected) < 8:
        return None

    def _rows(rows):
        return "\n".join(
            f"- [{r['category']}] {r['duration']:.0f}s "
            f"score {r['score']:.1f}: \"{r['hook']}\"" for r in rows[:40])

    edits = "\n".join(
        f"- wrote: \"{e['new']}\"  (replacing: \"{e['old']}\")"
        for e in hook_edits[:15] if e.get("new") and e.get("old"))
    prompt = f"""You are analyzing a video editor's decisions to learn their taste. They APPROVED these clips:

{_rows(kept)}

They REJECTED these:

{_rows(rejected) or '(none)'}

Hooks they rewrote by hand (their wording replacing the AI's):

{edits or '(none)'}

OUTPUT
Respond with ONLY a JSON object:
{{"prefer": ["3-5 concrete patterns they keep"], "avoid": ["2-4 patterns they kill"], "hook_style": "one sentence describing how they like hooks written"}}"""
    for attempt in range(config.CLAUDE_MAX_RETRIES + 1):
        try:
            reply = claude_code.ask(prompt)
            taste = claude_code.extract_json_object(reply)
            if taste.get("prefer"):
                (config.AUTOCLIP_HOME / "taste.json").write_text(
                    json.dumps(taste, indent=2))
                return taste
        except claude_code.ClaudeCodeError as e:
            log.warning("taste attempt %d failed: %s", attempt + 1, e)
            if attempt < config.CLAUDE_MAX_RETRIES:
                import time
                time.sleep(config.CLAUDE_RETRY_BACKOFF_SEC)
    return None
