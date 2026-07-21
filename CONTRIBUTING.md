# Contributing to AutoClip

Thanks for your interest in improving AutoClip. This guide covers the dev setup,
conventions, and how to submit changes.

Before anything else, read [`CLAUDE.md`](CLAUDE.md) — it lists the project's
**hard rules** (rights gate, idempotent stages, the single LLM adapter, etc.)
that all changes must respect.

## Development setup

**Prerequisites:** Python 3.12 (via [`uv`](https://docs.astral.sh/uv/)),
Node.js 20+, and the [Claude Code CLI](https://docs.claude.com/en/docs/claude-code)
authenticated on your `PATH`. See
[Platforms & requirements](README.md#platforms--requirements) for details.

```bash
git clone https://github.com/laxman-kc/autoclip.git
cd autoclip
make sync          # uv sync (worker) + npm install (web)
make dev           # run API + worker + web locally
```

Runtime data lives outside the repo in `~/AutoClip/` (override with
`AUTOCLIP_HOME`).

## Before you open a pull request

Run the checks locally:

```bash
cd apps/worker && uv run pytest        # Python unit tests
cd apps/web && npx tsc --noEmit        # typecheck the dashboard
```

- Keep pipeline stages **idempotent** — each writes its JSON artifact and can
  re-run without redoing earlier stages.
- **All LLM calls go through `apps/worker/autoclip/llm/adapter.py`.** Never call
  `claude` directly from a stage, and make sure the pipeline still works when
  the LLM call fails (signal-only fallback).
- Keep **heavy data on disk, metadata in SQLite** — never store media or large
  JSON blobs in the DB.
- Match the style, naming, and comment density of the surrounding code.
- If your change affects behavior described in `docs/`, update the relevant doc
  in the same PR.

## Commit messages

This project uses [Conventional Commits](https://www.conventionalcommits.org/):

```
type(scope): short summary in the imperative mood

Optional body explaining what and why.
```

Common types: `feat`, `fix`, `docs`, `refactor`, `perf`, `test`, `chore`.
Scope is optional (e.g. `render`, `web`, `adapter`). Examples:

```
feat(render): add nvenc encoder path for NVIDIA GPUs
fix(adapter): surface claude CLI stderr on non-zero exit
docs: document cross-platform requirements
```

## Reporting bugs & requesting features

Use the GitHub issue templates. For security-sensitive reports, follow
[`SECURITY.md`](SECURITY.md) instead of opening a public issue.

## License

By contributing, you agree that your contributions will be licensed under the
[MIT License](LICENSE).
