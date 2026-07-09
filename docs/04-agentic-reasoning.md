# 04 — Agentic Reasoning Pipeline (the Claude contract)

All AI reasoning runs through the user's **logged-in Claude Code CLI** in
headless mode. No API key, no separate billing.

## Ground rules

1. Every LLM call goes through `autoclip/llm/adapter.py`. Stages never invoke
   `claude` directly.
2. **One batched call per video** for scoring (all ~15 candidates in one
   prompt), not one call per candidate.
3. Claude receives **text only** — transcript excerpts and signal summaries.
   Never file paths, never tool access. `--max-turns 1`, no agentic looping.
4. Responses are cached to `llm_scores.json`; re-runs never re-ask unless
   `--force-llm`.
5. The pipeline must survive total LLM failure (offline, logged out, quota):
   fall back to signal-only scores and keep going.

## Invocation

```bash
claude -p --output-format json --model sonnet --max-turns 1 \
       --strict-mcp-config --mcp-config '{"mcpServers": {}}'
```

- Prompt is passed on **stdin** (prompts exceed argv comfort size).
- `--output-format json` wraps the reply in an envelope; the adapter parses
  the `result` field, then extracts the JSON block from it.
- `--model sonnet` for scoring (fast, cheap on quota). Configurable in
  `config.py` (`claude_model`). Use `haiku` for the tiny on-demand calls.
- `--strict-mcp-config --mcp-config '{}'` disables any user MCP servers —
  reasoning calls must not inherit tools.
- Timeout: 180 s. The binary path (`claude`) is configurable
  (`claude_binary`), never assumed to be on PATH.

## Adapter interface

```text
score_candidates(meta, candidates, preset) -> list[ClipVerdict]
    The stage-7 call. Builds prompt from the preset rubric template,
    invokes backend, validates, retries once on bad JSON, falls back.

regenerate_hook(meta, clip_type, current_hook, excerpt, style_note) -> str
    Small live call behind the review UI's ↻ button — one hook, max 9
    words, must differ from the current one. Old→new recorded in feedback.
analyze_feedback(approved[], rejected[]) -> WeightAdvice   (Phase 4, todo)
```

## Scoring prompt structure (template in `autoclip/llm/prompts/`)

```text
SYSTEM FRAMING
  You are a short-form video editor picking the best moments…
  Respond with a single JSON array, no prose, no markdown fence.

VIDEO CONTEXT
  title, duration, niche, detected language, transcript? yes/no

PRESET RUBRIC          ← swapped per preset, see docs/06
  e.g. funny: weight surprise, visible reaction, sound spike, payoff ≤ 5 s in…

CANDIDATES (one block each)
  [id 3] 00:42–01:08 (26 s)
  transcript: "…±10 s context around the window…"
  signals: motion spike at 0:44 (0.91), loudness spike at 0:45 (0.87),
           scene change at 0:47; silence ratio 8%
  scene-aligned: yes

OUTPUT SCHEMA (verbatim JSON Schema + one example object)
```

## Response contract (per candidate)

```json
{
  "id": 3,
  "score": 8.2,
  "breakdown": {"hook": 8, "action": 9, "emotion": 7, "clarity": 8, "loop_potential": 8},
  "clip_type": "funny_animal_reaction",
  "hook": "This dog's reaction is too funny",
  "caption": "one-sentence platform caption",
  "title_suggestion": "short title",
  "reason": "High motion, clear reaction, short setup",
  "suggested_trim": {"start_offset": -1.5, "end_offset": 0.0}
}
```

Rules enforced by the adapter (pydantic):
- `score` 0–10 float; `breakdown` values 0–10 ints; every candidate id present
  exactly once; `suggested_trim` offsets within ±5 s and result must stay
  within 15–60 s (else clamped, not rejected).
- Unknown ids or missing candidates → **one retry** with the validation error
  appended to the prompt. Second failure → signal-only fallback for the
  missing entries.

## Failure ladder

```text
claude exits non-zero / times out ──► retry once (fresh subprocess)
JSON invalid / schema mismatch ────► retry once with validation errors appended
still failing ─────────────────────► SignalOnlyFallback:
                                       score  = 10 × mean interest of window
                                       hook/caption = ""            (UI: "no AI")
                                       reason = "signal-only fallback"
pipeline continues; exit code stays 0; warning logged + surfaced in CLI output
```

## Cost & privacy posture

Text-only, a few KB per video, one call — negligible quota. Only transcript
excerpts and signal descriptions leave the machine; never the media files.
Fully-offline option (Ollama backend behind the same adapter interface) is a
Phase 4 item.
