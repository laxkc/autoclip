# 15 — Per-dimension preset system (Phase 13, supersedes docs/14 global looks)

User verdict on global templates: wrong abstraction. The professional
pattern (Submagic's ~40 named caption templates in categories; CapCut's
separate caption/effect/layout libraries) is **each dimension owns its
own preset gallery**:

| Dimension | Presets | Clip field |
|---|---|---|
| Captions | 12+ named caption templates | `caption_preset` |
| Color | grade presets (punchy, film-warm, B&W…) | `color_preset` |
| Layout | 4 framings (+ per-layout options) | `layout` |
| Motion | 6 named motion presets (research: punch-ins at audio
peaks, handheld shake, slow push, beat pulse — speed ramping
deliberately excluded, it desyncs speech) | `effects.motion` |
| Audio | music moods + 6 voice-polish chains (Clean/Podcast Pro/
Deep/Crisp/Radio/Raw — highpass/denoise/compress/EQ/de-ess before the
music duck) + voice DUB (`effects.dub_lang`: Claude translates the
transcript segments, edge-tts neural voices re-speak them, each line
tempo-fitted into its transcript window and mixed at the right
offsets; REPLACES the original speech; None on any failure → original.
Dub translation is TRANSCREATION (adapter.translate_dub, cached as
dubv2|lang): natural spoken language a native speaker would say —
restructure freely, idiomatic, roughly time-matched — NOT the caption
path's literal length-matched translation. Male/female neural voice
per language (effects.dub_voice). VOICE CHARACTERS (effects.dub_style,
~/AutoClip/presets/voices.json): Default/Narrator/Energetic/Casual/
Deep Movie/Calm — en swaps real neural voices (Christopher/Guy/Brian/
Andrew/Steffan); ne/hi have ONE male voice so characters are prosody
(--rate/--pitch, = syntax required for negatives) + ffmpeg EQ shaped.
PREVIEWS: GET /dub-preview auditions a cached TTS sample per
(lang,gender,style) — language/gender/character pills play it on
click; voice-polish pills route the canvas audio through a WebAudio
approximation of the ffmpeg chain
audio). Needs internet at render time. | `effects.music/audio/dub_lang` |
| SAM3 | spotlight, bg-blur, (trails gated) | `effects` |

## Files

`~/AutoClip/presets/captions.json` and `colors.json` — seeded from code
built-ins on first read, user file wins (brand kit). Caption preset
params feed the parameterized ASS engine (subtitles v2): font, size,
fill, uppercase, keyword_colors rotation, outline(+colour), shadow,
back_box(+colour), position, animation (pop|karaoke|none), grouping.
Color preset = {contrast, saturation, gamma, warmth, brightness,
sh_cool (teal shadows), hi_warm (warm highlights — the teal-orange
split), vignette, grain} rendered as eq + colorbalance (+noise,
+vignette) ahead of every layout graph. 12 grades incl. teal_orange,
golden_hour, faded, noir, cinema_dark. Motion preset = {base_zoom,
punch, pulse, shake}; shake = dual-sine crop jitter with 2% zoom
headroom so the window never leaves the frame. Preset files MERGE:
user keys win, new built-ins appear on upgrade.

## Resolution order at render time

caption_preset → legacy clip.template captions → caption_style enum.
color_preset → legacy template grade → none. Legacy paths stay so old
clips render unchanged.

## Defaults

`presets.for_line(slug,label)` assigns caption_preset + color_preset +
effects per content line (code heuristic, no LLM call) so new clips
arrive styled.

## API / UI

GET /presets → {captions:{...}, colors:{...}}. Feedback accepts
caption_preset / color_preset. Style tab = one horizontally scrollable
visual preset row per section (simulated on the clip's own thumbnail);
the global TEMPLATES gallery is removed.

## Next (13b/13c, planned)

Revideo (MIT) overlay engine for browser-grade caption animation with
ASS fallback; SAM3 track data as engine props (pinned stickers,
follow-reframe; glow/color-pop/trails unlock with server masks).
