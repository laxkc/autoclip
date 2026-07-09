# 06 — Presets & Scoring Rubrics (LEGACY)

> **Superseded by docs/08-dynamic-categories.md.** Categories are now
> invented per-video by the profiling pass; the fixed presets below remain
> only as a CLI option and internal fallback. The UI always uses auto mode
> with an optional focus hint.

A preset changes two things:
1. **Signal weights** in stage 6 (candidate generation) — `config.py`.
2. **The rubric block** in the Claude scoring prompt — `autoclip/llm/prompts/`.

## Signal weights per preset (stage 6)

| signal | funny | emotional | educational | viral | best10 |
|---|---|---|---|---|---|
| audio_spike | 0.30 | 0.15 | 0.05 | 0.25 | 0.20 |
| motion | 0.30 | 0.15 | 0.05 | 0.25 | 0.20 |
| audio_energy | 0.15 | 0.20 | 0.10 | 0.15 | 0.15 |
| speech_density | 0.05 | 0.20 | 0.50 | 0.10 | 0.20 |
| scene_change | 0.20 | 0.10 | 0.05 | 0.20 | 0.15 |
| silence (negative) | −0.20 | −0.05 | −0.20 | −0.20 | −0.15 |

(`best10` also raises the candidate count to ~25 and returns top 10.)

## Rubric blocks (verbatim guidance Claude receives)

### funny
Prioritize: surprise, visible reaction, sudden movement, sound spike, clear
payoff within 5 s of the hook. A funny clip needs setup ≤ 3 s. Penalize:
moments needing prior context, payoffs that arrive after 10 s.

### emotional
Prioritize: story arc inside the window (situation → turn → resolution),
mother/child or rescue moments, music/voice emphasis, a clear feeling the
viewer names instantly. Penalize: arcs cut mid-story, ambiguous stakes.

### educational
Prioritize: one complete thought — a question answered or a fact explained
start-to-finish inside the window, clear speech, "I didn't know that" value.
Penalize: explanations referencing earlier video, jargon without payoff.

### viral
Prioritize: first 3 seconds stop the scroll, strong single payoff, loopable
ending (last frame flows into first), works with sound off (visual story).
Penalize: slow builds, endings that resolve too neatly to re-loop.

### best10
Balanced: pick the 10 most reusable standalone moments across all types;
label each with its `clip_type`.

## Animal-niche signal vocabulary (used inside every rubric)

sudden movement · funny reaction · animal–human interaction · unexpected
behavior · cute close-up · sound spike · crowd reaction · before/after moment
· predator/prey tension · mother–child moment · rare behavior

## clip_type values

`funny_animal_reaction · emotional_rescue · educational_fact · viral_moment ·
action · cute · before_after · other`
