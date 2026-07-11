"""Backend: headless Claude Code subprocess (docs/04 invocation contract).

claude -p --output-format json --model <m> --max-turns 1, prompt on stdin,
MCP disabled so reasoning calls never inherit tools.
"""

from __future__ import annotations

import json
import subprocess

from .. import config


class ClaudeCodeError(RuntimeError):
    pass


def ask(prompt: str, allow_read: bool = False, max_turns: int = 1) -> str:
    """Send one prompt, return Claude's raw text reply.

    allow_read grants ONLY the Read tool (keyframe description needs to
    open image files); everything else stays tool-less text reasoning.
    """
    cmd = [
        config.CLAUDE_BINARY, "-p",
        "--output-format", "json",
        "--model", config.CLAUDE_MODEL,
        "--max-turns", str(max_turns),
        "--strict-mcp-config", "--mcp-config", '{"mcpServers": {}}',
    ]
    if allow_read:
        cmd += ["--allowedTools", "Read"]
    try:
        proc = subprocess.run(
            cmd, input=prompt, capture_output=True, text=True,
            timeout=config.CLAUDE_TIMEOUT_SEC,
        )
    except FileNotFoundError as e:
        raise ClaudeCodeError(
            f"claude binary not found at '{config.CLAUDE_BINARY}'") from e
    except subprocess.TimeoutExpired as e:
        raise ClaudeCodeError(
            f"claude timed out after {config.CLAUDE_TIMEOUT_SEC}s") from e

    if proc.returncode != 0:
        # error detail often arrives in the stdout JSON envelope, not stderr
        detail = proc.stderr.strip()
        if not detail and proc.stdout.strip():
            try:
                env = json.loads(proc.stdout)
                detail = str(env.get("result") or env.get("error") or "")[:500]
            except json.JSONDecodeError:
                detail = proc.stdout.strip()[:500]
        raise ClaudeCodeError(
            f"claude exited {proc.returncode}: {detail}")

    try:
        envelope = json.loads(proc.stdout)
    except json.JSONDecodeError as e:
        raise ClaudeCodeError(
            f"claude output was not JSON envelope: {proc.stdout[:200]}") from e

    if envelope.get("is_error"):
        raise ClaudeCodeError(f"claude reported error: {envelope.get('result')}")
    result = envelope.get("result")
    if not isinstance(result, str) or not result.strip():
        raise ClaudeCodeError("claude envelope had empty result")
    return result


def extract_json_object(text: str) -> dict:
    """Pull the first JSON object out of a reply (tolerates prose/fences)."""
    import json as _json
    start = text.find("{")
    if start == -1:
        raise ClaudeCodeError("no JSON object in reply")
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
                    try:
                        return _json.loads(text[start:i + 1])
                    except _json.JSONDecodeError as e:
                        raise ClaudeCodeError(f"bad JSON object: {e}")
    raise ClaudeCodeError("unterminated JSON object in reply")


def extract_json_array(text: str) -> list:
    """Pull the first JSON array out of a reply (tolerates stray prose/fences)."""
    start = text.find("[")
    if start == -1:
        raise ClaudeCodeError("no JSON array in reply")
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
            if ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    return json.loads(text[start:i + 1])
    raise ClaudeCodeError("unterminated JSON array in reply")
