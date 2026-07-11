# 07 — Build Phases & Status

## Phase 1 — CLI pipeline  ◀ CURRENT

`uv run autoclip process VIDEO.mp4 --preset funny`
→ prints top-5 candidates (times, scores, hooks, reasons)
→ renders 5 vertical subtitled MP4s into the library folder.

Flags: `--preset` (funny|emotional|educational|viral|best10), `--fast`
(whisper tiny), `--no-llm` (signal-only, skip Claude), `--force` (redo stages),
`--top N`, `--no-render`.

**Accept when:** on a real animal video, ≥3 of 5 clips are genuinely postable.

## Phase 2 — API + jobs  ✅ DONE (2026-07-09)

FastAPI wraps the pipeline; SQLite jobs table + worker process; media served
over HTTP; yt-dlp metadata path for owned YouTube links.
**Accepted:** upload + poll + clip list + render-on-approve + download all
verified via curl; analysis_only render returns 403 at the API and raises in
the worker. Run with `make dev` (API on :8787 — 8000 is taken on this
machine; worker polls the jobs table). API+worker live in the `autoclip`
package (`autoclip/api.py`, `autoclip/worker.py`, `autoclip/db.py`) — the
`apps/api` split can happen if they ever separate.

## Phase 3 — Dashboard  ✅ ACCEPTED (2026-07-09)

Automated Playwright E2E (`apps/web/tests/e2e.mjs`, run against `make dev`):
11/11 checks — library, rights-gate blocking, upload→process→clips, heatmap,
hook-edit persistence, approve→render→download (12MB MP4), reject,
analysis-only guard; zero console errors. Screenshots verified visually.
Bugs found by testing and fixed: (1) template globals.css overrode the dark
theme in light-mode browsers (unlayered body rule beats Tailwind utilities;
also required clearing Turbopack's persistent `.next` cache to see the fix);
(2) re-processing a video duplicated already-approved clips — worker now
skips candidates overlapping kept clips.

## Phase 3 (original spec)

Next.js 16 (apps/web): Library / New video (rights gate + preset) /
Job progress (stage chips + polling) / Clip review (source-seek preview,
signal heat-map, hook/caption/trim editing, approve → render → download,
reject; analysis_only videos show "export disabled").
`make dev` runs api (:8787) + worker + web (:3000). Small API calls go
through the Next `/api/*` rewrite proxy; **uploads go directly to FastAPI**
(Next proxy caps request bodies at 10MB). All routes and every API call the
UI makes were verified over HTTP; visual click-through by the user is the
remaining acceptance step. Deferred to Phase 4: word-snap trim, hook
regenerate button.

## Phase 4 — Quality upgrades (in order)

1. ✅ YOLOv8n animal/subject detection → `subject_presence/size/cx` signal
   columns + subject-centered 9:16 crop (2026-07-09; verified on duckling
   footage: animals in 47/181s, crop offsets ±129px tracking the subject)
2. ✅ Hook regenerate: `adapter.regenerate_hook` (small live Claude call),
   `POST /clips/{id}/regenerate_hook`, ↻ button in the review UI; the
   old→new hook pair lands in `feedback` (source: "regenerate") (2026-07-09)
3. ✅ Word-snap trim: review UI trim inputs snap to the nearest whisper word
   boundary within 1.5 s on blur (2026-07-09)
4. ✅ Loop-potential detection: first/last-frame similarity per candidate,
   appended to the signal summary Claude scores against (2026-07-09)
5. Full preset rubric library refinement
6. Watermark/logo **detector** → warn + require rights confirmation (never remove)
7. Feedback-driven tuning: Claude analyzes approved vs rejected clips → weight advice
8. Ollama backend option (fully offline reasoning)

## Never building

Auto-posting · arbitrary-video downloader · watermark removal · mobile app ·
from-scratch timeline editor.

## Phase 5 — Redesign + multi-category (2026-07-09)  ✅

User-driven revision, all verified by 15/15 Playwright E2E checks:
- **Auto multi-category mode is the default**: Claude assigns each candidate
  its best-fit category and scores it against that category's rubric; top 3
  per category become clips (`select_clips`). Presets remain under Advanced.
- Rights wall removed from the form: uploads default owned (footnote opt-out
  to analysis-only); YouTube keeps the license check + "my channel" checkbox.
  Backend enforcement unchanged.
- Delete video / delete clip endpoints + confirm UI; Exports page grouped by
  category with zip download (`/exports`, `/exports/zip?category=`).
- Real ffmpeg thumbnails (video poster + per-clip frame, on-demand, cached).
- Professional UI: library card grid with live status chips, category-grouped
  review with breakdown bars, toasts, skeletons, sticky nav.
- Correctness: trim offsets clamp to ±5 (were rejected — cost clips their
  hooks); fallback scores capped at 6.9; live transcribe progress; orphaned
  running jobs requeue on worker start.

## Phase 7 — Content Production Brain  ◀ CURRENT (design: docs/09)

Categories become content lines with yield quotas (2 clips/5min benchmark,
min 3/line); per-category semantic mining guarantees line depth; then
compilation/series builder, production board UI, posting plan export.

**7a ✅ ACCEPTED 2026-07-10:** documentary yields 20 clips, all 5 lines
filled exactly to quota (4 each), 35 semantic nominations spread across the
whole video, zero fallback. Fix along the way: scoring is now CHUNKED
(SCORING_BATCH_SIZE=14 per call) — 40 verdicts in one call exceeded the
timeout; a failed chunk now costs only that chunk. Remaining after 7b: 7c production board, 7d posting plan.

**7b ✅ ACCEPTED 2026-07-10:** AI content plans per filled line (compilation
with ordered beats or Part-1/2/3 series), multi-clip renderer (uniform
segment encode + concat stream-copy, hook card on beat 1, PART n hooks for
series), plan cards in the UI. Verified end-to-end on an owned narrated
test video: profiler invented cooking lines, planner produced "3 kitchen
disasters that got out of hand", rendered 41s 1080x1920 compilation from 3
beats. Fix found by testing: nomination merge used min-size overlap and
swallowed every beat inside a large signal window — now requires mutual
coverage (max). E2E 15/15.

**7c ✅ ACCEPTED 2026-07-10:** production board — per-line quota badges
(n/quota ⚠), "mine more" (mine_more job: targeted mine_line prompt with
exclusion windows → score chunk → up to 3 new clips; wild-facts line grew
4→7 on the documentary), beat reordering on plan cards (PATCH /plans/{id},
resets to proposed for re-render), Exports page → Content Lines (GET /lines:
all non-rejected clips across videos grouped by label; unrendered clips link
back to review). Nomination-vs-existing overlap tolerance 30%. E2E 15/15.
**7d ✅ ACCEPTED 2026-07-10:** GET /posting-plan (json/csv) — deterministic
3-week batch schedule: daily pillar rotation across ALL videos' lines,
rendered compilations/series as weekly anchors, unrendered clips flagged
with what to render first; buttons on the Content Lines page. Phase 7
complete — the Content Production Brain (docs/09) is fully shipped.

## Phase 14 — Feedback-driven taste tuning  ✅ (2026-07-10)

adapter.analyze_feedback learns the editor's taste from all keep/kill/
hook-edit decisions (one batched Claude call) → ~/AutoClip/taste.json →
injected into every scoring prompt ("THIS EDITOR'S TASTE … weight it
heavily"). POST /taste/rebuild (+GET /taste); "Learn my taste" button in
the settings gear. Verified on 532 real decisions: the learned profile
correctly extracted the user's actual patterns (keeps resolved
outcomes/stakes, kills pure cuteness/teasers/meta-commentary) and the
block reaches build_scoring_prompt (asserted). Needs 8+ decisions.

## Phase 13 — Per-dimension preset system  ◀ CURRENT (design: docs/15)

13a captions/colors preset files + clip fields + render resolution +
per-section preset rows in the Style tab (global template gallery
removed). 13b Revideo overlay engine (ASS fallback). 13c SAM3 track
data as engine props. **Accept when:** every caption preset renders
frame-verifiably distinct, color presets grade the footage, UI rows
round-trip, E2E green.
**13b ✅ ACCEPTED 2026-07-10:** Revideo (MIT) caption engine in
apps/engine — transparent ProRes-4444 overlays (alpha proven by
compositing over red), 0.9x realtime on the M4 (VP9 rejected at 2.1x);
ffmpeg composites, ASS fallback for karaoke/boxed/translations/
no-node. Gotchas: exporter format comes from projectSettings.exporter.
options.format not the outFile extension; -c:v before -i names a
DECODER.
**13c-1 ✅ (2026-07-10):** subject-follow reframe — SAM3 boxes →
smoothed piecewise crop-x expr (≤24 segments). Verified via synthetic
tracks (tunnel was down — which proved the silent static fallback);
NOT scene-cut aware yet, so the switch defaults off.
LIVE-VERIFIED 2026-07-10 (tunnel restored): 30 real tracked points on
duckling footage; at t=7s the static crop misses the subject entirely
while the follow crop has the duck in frame — the reframe rescues the
subject. mean|diff| vs static: 40.9/38.1/18.4 across timestamps.
**13d ✅ (2026-07-10):** editor workspace — three-pane redesign
(280px thumbnail strip / canvas stage 340px / 330px inspector),
E2E 15/15. Selector contract: [data-clip-row], section h3, hook input
label, Save edits / Approve & render / Download MP4 / Delete.
**Motion+Color ✅ (2026-07-10):** 6 motion presets (speed ramping
excluded — desyncs speech) + 12 grades incl. real teal-orange split
toning (highlights R-B +42→+77 measured); live canvas motion
simulation. zsh does not word-split unquoted vars — a first A/B was
invalid and redone.
**Audio suite ✅ (2026-07-10):** 6 voice-polish chains verified
spectrally (radio: <200Hz 9.7→3.5%); edge-tts neural dubbing — dub
REPLACES speech, tempo-fitted per transcript segment, whisper detects
the dubbed worker render as the target language (es p=0.92, ne
p=0.86). Languages narrowed to Nepali/Hindi/English; Devanagari
captions tofu-free in libass via macOS font fallback.
**Process lesson:** doc patches via unconditional str.replace silently
no-opped THREE acceptance entries (this block restores them) — always
assert the replacement actually changed the text.

**13a ✅ ACCEPTED 2026-07-10:** 12 caption presets + 7 color presets
(~/AutoClip/presets/*.json, user file wins). Verified without bias:
neon/karaoke/yellow-bar frame-checked (an apparent karaoke/yellow-bar
failure was a false alarm — caption GAP at the probed timestamp;
isolated ASS burns + multi-timestamp probes proved all three render;
lesson: probe multiple timestamps before declaring a caption bug).
B&W grade verified numerically (channel spread 2.3 vs 60 on the same
footage region). Per-dimension Style tab rows round-trip (neon+bw via
click test); live preview applies the active color preset (CSS
filter) and the caption preset's case/colours. Found+fixed:
assColor(undefined) fell back to yellow, tinting non-keyword words.

## Phase 12 — Templates + Style redesign + SAM3 pack v2 (superseded by 13)

12a Templates: one named look = layout+captions+music+effects bundle.
Built-ins (hormozi/podcast/cinematic/spotlight-doc/chaos/clean) seeded to
~/AutoClip/templates.json (user-editable brand kit); clips.template
column; code heuristic assigns a starting template per clip from its
content line; editing a control flips to custom. GET /templates; feedback
accepts template and applies the bundle server-side.
12b Style tab redesign: visual template gallery (mini previews on the
clip's own thumbnail) first, existing controls in a collapsed Customize
accordion; template tag on rows + canvas badge.
12c SAM3 pack v2: subject-follow reframe (lerped crop x from tracked
boxes), subject-centered punches, caption placement avoiding the subject,
track-in intro. All degrade gracefully without the tunnel.
**Accept when:** template tap restyles a render end-to-end (frame
verified), gallery live in UI, subject-follow verified smooth, E2E green.

## Phase 11 — Watermark detection (warn-only)

Detect static logos/watermarks in the source so the user knows exported
clips will carry them. HARD RULE: detection + warning ONLY — we never
remove, blur, or cover marks. Method: sample ~12 frames evenly, static
mark = low temporal variance + sharp edges in the mean frame; connected
regions filtered by size/aspect → `watermark.json` (normalized boxes +
confidence). Runs after signals in the pipeline; `GET
/videos/{id}/watermark` computes-and-caches on demand for existing
videos; the video page shows an amber warning chip when detected.
**Accept when:** a synthetic video with a burned-in corner logo detects
true, a clean video detects false, chip verified in the UI.
**✅ ACCEPTED 2026-07-10:** synthetic burned-in logo detected (top-right
box found); REAL-WORLD validation: the HBR interview's actual
Harvard-Business-Publishing watermark detected at exactly its position
(x .75, y .80, conf .63) with zero other regions, and real duckling
footage detects false. Chip frame-verified on the video page.
Caveat: synthetic test-pattern sources (testsrc2) false-positive
because their content is inherently static — fine for a warn-only
feature. Gotcha: cv2 stats leak np.float64 into dicts; cast float()
before json.dumps.

## Phase 10 — Effects & audio suite  (design: docs/13)

Music bed + smart ducking, punch-zooms at audio spikes, denoise, animated
hooks, translated captions, compilation xfade transitions; SAM3 mask
effects gated on server masks (spec in docs/10).
**Accept when:** music+punch render verified on real footage, translated
captions frame-verified, E2E green.
**✅ ACCEPTED 2026-07-10:** all four pillars verified on real footage —
music-only path proven on a silent-source clip (output carries the bed,
mean -15 dB); speech+music ducking graph renders (afftdn → loudnorm →
asplit → sidechaincompress → amix+limiter); punch-zoom frame-verified
(visible 1.13x punch at an audio-spike moment vs 1s earlier); Spanish
captions frame-verified and cached in translations.json; plan renders use
xfade+acrossfade (duration arithmetic confirmed: 36.0s of beats → 35.6s)
with concat fallback proven on silent segments. Effects UI in the Style
tab round-trips music/punch/caption-lang via POST feedback; mask effects
(spotlight/bg-blur/trails) ship disabled until the SAM3 service returns
masks. Bugs found by testing: a function-local `import json` placed after
its first use made the effects feedback branch raise UnboundLocalError
(silent 500); the ducking graph consumed [sp] twice — ffmpeg filter pads
are single-consumer, fixed with asplit.

## Phase 9 — UI design system  ◀ CURRENT (design: docs/12)

Properties panel restructure (device-frame canvas, scrubber with word-snap
trim handles, Edit/Style/Info tabs, pinned actions), lucide icons + score
rings, brand-default settings, consistency pass.
**✅ ACCEPTED 2026-07-10:** device-frame canvas (bounded 9:16 bezel for all
layouts), scrubber with draggable word-snap trim handles, Edit/Style/Info
tabs with pinned decision actions, lucide icons replacing all emoji
controls, ScoreRing on rows + Info tab, brand-defaults settings
(GET/PATCH /settings -> ~/AutoClip/settings.json, read at render time),
breadcrumb. E2E 15/15. Note: icon-only buttons take their accessible name
from title=, and Playwright role-name matching is substring — tests must
use exact: true on generic names like "Delete".

## Phase 8 — Adaptive layouts  ◀ CURRENT (design: docs/11)

Four render layouts (crop / blur / headline / stack) chosen by the AI per
clip, user-overridable with live preview simulation; safe-zone-aware text.
**Accept when:** one clip per layout rendered from real footage and
frame-verified; E2E green.

## Phase 6 — Dynamic categories  ✅ DONE 2026-07-09 (design: docs/08)

Two-pass reasoning: profile the video (kind, audience, invented categories,
signal emphasis) → score candidates against the video's OWN categories.
Removes all hardcoded niche vocabulary; works for any genre.
**Accept when:** the documentary and a different-genre video each get
sensible self-invented categories, E2E green.

## Status log

- 2026-07-09: Docs written. Phase 1 implementation started.
- 2026-07-09: Phase 1 CLI complete and smoke-tested end-to-end on a synthetic
  video (stages 1-8 incl. render) plus a live `claude -p` scoring call.
  Notes: Homebrew ffmpeg lacks libass → `config.ffmpeg_paths()` falls back to
  the bundled static-ffmpeg full build. `--mcp-config` needs
  `{"mcpServers": {}}`. Next: validate on a real animal video (Phase 1
  acceptance), then Phase 2.
