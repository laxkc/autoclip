# Security Policy

## Reporting a vulnerability

If you discover a security vulnerability in AutoClip, please report it
**privately** — do not open a public issue.

Use GitHub's [private vulnerability reporting](https://github.com/laxman-kc/autoclip/security/advisories/new)
("Report a vulnerability" under the repository's **Security** tab).

Please include:

- a description of the issue and its potential impact,
- steps to reproduce (a proof of concept if possible), and
- any suggested remediation.

You can expect an initial acknowledgement within a few days. We'll keep you
updated on progress and coordinate disclosure once a fix is available.

## Scope & notes

AutoClip is a **local-first** application: the pipeline runs on your machine and
your media stays local. Keep the following in mind:

- **Third-party tools.** AutoClip shells out to the
  [Claude Code CLI](https://docs.claude.com/en/docs/claude-code) and uses
  `yt-dlp`, `ffmpeg` (via `static-ffmpeg`), and ML model weights. Vulnerabilities
  in those upstream tools should be reported to their respective projects.
- **Secrets.** Never commit API keys, tokens, or `.env` files. The repository's
  `.gitignore` excludes `.env*` (except `.env.example`).
- **Untrusted input.** Processing videos from untrusted sources (e.g. arbitrary
  YouTube URLs) runs third-party download/transcode code on your machine — use
  the same caution you would with any media tool.

## Supported versions

AutoClip is in active development and does not yet publish versioned releases.
Security fixes are applied to the `main` branch.
