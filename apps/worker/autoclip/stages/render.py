"""Stage 8 — Render: trim, 9:16 crop, subtitles, hook, loudnorm, encode.

Rights gate enforced HERE (docs/01): analysis_only videos never render.
Falls back from h264_videotoolbox to libx264 if the hardware encoder fails.
"""

from __future__ import annotations

import json
import logging
import re
import subprocess
from datetime import datetime
from pathlib import Path

from .. import config, subtitles
from ..library import VideoLibrary
from ..schemas import ClipVerdict, Signals, Transcript, VideoMeta
from .ingest import RightsError

log = logging.getLogger("autoclip.render")


def subject_crop_offset(signals: "Signals", meta: VideoMeta,
                        start: float, end: float) -> int:
    """Crop X offset (px) that centers the 9:16 window on the median
    detected subject position over the clip. 0 when no subject data."""
    cx_col = signals.columns.get("subject_cx")
    presence = signals.columns.get("subject_presence")
    if not cx_col or not presence:
        return 0
    lo = max(0, int(start))
    hi = min(len(cx_col), int(end) + 1)
    vals = [cx for cx, p in zip(cx_col[lo:hi], presence[lo:hi]) if p > 0]
    if not vals:
        return 0
    cx = sorted(vals)[len(vals) // 2]
    scale = config.RENDER_HEIGHT / meta.height
    margin = max(0.0, meta.width * scale - config.RENDER_WIDTH)
    offset = (cx - 0.5) * margin
    return int(max(-margin / 2, min(margin / 2, offset)))


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "clip"


def _run_ffmpeg(args: list[str]) -> None:
    proc = subprocess.run(args, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {proc.stderr[-800:]}")


def _two_person_centers(lib: VideoLibrary, start: float,
                        end: float) -> "list[float] | None":
    """Two largest person boxes → sorted normalized cx pair (the stack
    layout's speaker regions). Samples SEVERAL frames across the window —
    any single frame can be a wipe/crowd shot with no usable people."""
    try:
        import cv2
        from ultralytics import YOLO
    except ImportError:
        return None
    models_dir = config.AUTOCLIP_HOME / "models"
    local = models_dir / config.YOLO_MODEL
    model = YOLO(str(local) if local.exists() else config.YOLO_MODEL)
    cap = cv2.VideoCapture(str(lib.source))
    try:
        span = end - start
        for frac in (0.5, 0.35, 0.65, 0.2, 0.8):
            cap.set(cv2.CAP_PROP_POS_MSEC, (start + frac * span) * 1000)
            ok, frame = cap.read()
            if not ok:
                continue
            res = model.predict(frame, classes=[0], conf=0.35,
                                verbose=False)[0]
            if len(res.boxes) < 2:
                continue
            fw = frame.shape[1]
            boxes = sorted(res.boxes.xyxy.tolist(),
                           key=lambda b: -(b[2] - b[0]) * (b[3] - b[1]))[:2]
            return sorted((b[0] + b[2]) / 2 / fw for b in boxes)
    finally:
        cap.release()
    return None


def _layout_graph(layout: str, meta: VideoMeta, lib: VideoLibrary,
                  start: float, end: float, crop_x_offset: int,
                  ass_arg: str,
                  punch_times: "list[float] | None" = None,
                  base_zoom: float = 0.06,
                  follow_x: "str | None" = None,
                  pulse: float = 0.0, shake: int = 0
                  ) -> tuple[str, str, bool]:
    """(filter string, effective layout, is_complex) per docs/11."""
    w, h = config.RENDER_WIDTH, config.RENDER_HEIGHT

    if layout == "stack":
        centers = _two_person_centers(lib, start, end)
        if not centers:
            layout = "blur"  # graceful: never fail a render on layout
        else:
            ch = meta.height
            cw = min(meta.width, round(ch * (w / (h / 2))))
            xs = [max(0, min(meta.width - cw,
                             round(c * meta.width - cw / 2)))
                  for c in centers]
            graph = (
                f"[0:v]split=2[a][b];"
                f"[a]crop={cw}:{ch}:{xs[0]}:0,scale={w}:{h // 2}:flags=lanczos[top];"
                f"[b]crop={cw}:{ch}:{xs[1]}:0,scale={w}:{h // 2}:flags=lanczos[bot];"
                f"[top][bot]vstack,ass='{ass_arg}'[v]"
            )
            return graph, "stack", True

    if layout == "blur":
        graph = (
            f"[0:v]split=2[bg][fg];"
            f"[bg]scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={w}:{h},gblur=sigma=25,eq=brightness=-0.12[bgb];"
            f"[fg]scale={w}:-2:flags=lanczos,crop={w}:'min(ih,{h})'[fgs];"
            f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2,ass='{ass_arg}'[v]"
        )
        return graph, "blur", True

    if layout == "headline":
        # video centered at ~45% height on a near-black panel; the big
        # persistent headline lives in the top panel (subtitles.py)
        graph = (
            f"[0:v]scale={w}:-2:flags=lanczos,crop={w}:'min(ih,1350)',"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)*45/100:color=0x0e0e0e,"
            f"ass='{ass_arg}'[v]"
        )
        return graph, "headline", True

    # default: subject-tracked full-bleed crop, plus motion: a subtle
    # constant push-in and abrupt PUNCH zooms at audio spikes (docs/13) —
    # implemented as a time-expression crop (crop supports t), which is
    # sturdier than zoompan for real video
    dur = max(0.1, end - start)
    terms = []
    if config.runtime_settings()["motion_zoom"] and base_zoom > 0:
        terms.append(f"{base_zoom}*min(t/{dur:.2f},1)")
    if pulse > 0:  # beat pulse: soft periodic push (docs/15 motion)
        terms.append(f"{pulse}*pow(sin(t*2.6),2)")
    if shake > 0:  # keep headroom so the jitter never leaves the frame
        terms.append("0.02")
    for pt in (punch_times or [])[:config.PUNCH_MAX]:
        terms.append(
            f"{config.PUNCH_ZOOM}*between(t,{pt:.2f},{pt + config.PUNCH_SEC:.2f})")
    zoom = ""
    if terms:
        f_expr = "1+" + "+".join(terms)
        zoom = (f"crop=w='iw/({f_expr})':h='ih/({f_expr})'"
                f":x='(iw-iw/({f_expr}))/2':y='(ih-ih/({f_expr}))/2',"
                f"scale={w}:{h}:flags=lanczos,")
    jx = (f"+{shake}*sin(t*12.7)+{shake * 0.6:.1f}*sin(t*7.9)"
          if shake > 0 else "")
    jy = (f"+{shake * 0.8:.1f}*sin(t*11.3)+{shake * 0.5:.1f}*sin(t*6.1)"
          if shake > 0 else "")
    x_part = (f"x='{follow_x}{jx}'" if follow_x
              else f"x='(iw-ow)/2+{crop_x_offset}{jx}'")
    vf = (
        f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={w}:{h}:{x_part}:y='(ih-oh)/2{jy}',"
        f"{zoom}ass='{ass_arg}'"
    )
    return vf, "crop", False


def follow_x_expr(boxes: list, meta, w: int = 1080,
                  h: int = 1920) -> "str | None":
    """Subject-follow reframe (docs/15 13c): piecewise-linear crop-x
    expression from SAM3 tracked boxes so the 9:16 window pans with the
    subject. Points are bucketed per second and smoothed; returns an
    ffmpeg expr in scaled-source pixels, or None if too few points."""
    if not boxes or len(boxes) < 3:
        return None
    scale = max(w / meta.width, h / meta.height)
    iw_s = meta.width * scale
    max_x = max(0.0, iw_s - w)
    # bucket cx per second, then 3-tap smooth
    buckets: dict[int, list[float]] = {}
    for t, cx, *_ in boxes:
        buckets.setdefault(int(t), []).append(cx)
    pts = sorted((sec + 0.5, sum(v) / len(v)) for sec, v in buckets.items())
    if len(pts) < 2:
        return None
    xs = [min(max(cx * iw_s - w / 2, 0.0), max_x) for _, cx in pts]
    xs = [xs[0]] + [(xs[i - 1] + xs[i] + xs[i + 1]) / 3
                    for i in range(1, len(xs) - 1)] + [xs[-1]]
    pts = [(t, x) for (t, _), x in zip(pts, xs)][:24]  # cap expr length
    expr = f"{pts[-1][1]:.0f}"
    for (t0, x0), (t1, x1) in reversed(list(zip(pts, pts[1:]))):
        seg = (f"{x0:.0f}+({x1:.0f}-{x0:.0f})*"
               f"(t-{t0:.2f})/{t1 - t0:.2f}")
        expr = f"if(lt(t,{t1:.2f}),{seg},{expr})"
    return f"if(lt(t,{pts[0][0]:.2f}),{pts[0][1]:.0f},{expr})"


def _pick_music(mood: "str | None", seed: str) -> "Path | None":
    """Deterministic pick from the user-supplied mood folder (docs/13)."""
    if not mood or mood == "off":
        return None
    folder = config.MUSIC_DIR / mood
    files = sorted(p for p in folder.glob("*")
                   if p.suffix.lower() in (".mp3", ".m4a", ".wav", ".aac"))
    if not files:
        return None
    return files[sum(ord(ch) for ch in seed) % len(files)]


def punch_times_from_signals(lib: VideoLibrary, start: float,
                             end: float) -> list[float]:
    """Audio-spike moments inside the window (relative seconds) — where
    the punch zooms land. Max PUNCH_MAX, ≥2s apart, none in the first 1s."""
    if not lib.signals.exists():
        return []
    import json
    cols = json.loads(lib.signals.read_text())["columns"]
    spikes = cols.get("audio_spike", [])
    out: list[float] = []
    lo, hi = int(start) + 1, min(int(end), len(spikes))
    for i in range(lo, hi):
        if spikes[i] > config.PUNCH_SPIKE_MIN:
            rel = i - start + 0.2
            if all(abs(rel - o) >= 2.0 for o in out):
                out.append(rel)
            if len(out) >= config.PUNCH_MAX:
                break
    return out


MASK_FPS = 8


def _write_mask_seq(boxes: list, duration: float, out) -> str:
    """Grayscale PNG sequence (white feathered ellipse on black) that
    follows the tracked subject — the alphamerge mask for the SAM3
    box-driven effects. Boxes are (t_rel, cx, cy, w, h) normalized."""
    import shutil

    import numpy as np
    from PIL import Image

    mask_dir = out.parent / f".masks_{out.stem}"
    shutil.rmtree(mask_dir, ignore_errors=True)
    mask_dir.mkdir(parents=True)

    W, H = 640, 360
    yy, xx = np.mgrid[0:H, 0:W]
    xs, ys = xx / W, yy / H
    boxes = sorted(boxes)

    def box_at(t: float):
        if t <= boxes[0][0]:
            return boxes[0][1:]
        for a, b in zip(boxes, boxes[1:]):
            if a[0] <= t <= b[0]:
                f = (t - a[0]) / max(b[0] - a[0], 1e-6)
                return tuple(pa + f * (pb - pa)
                             for pa, pb in zip(a[1:], b[1:]))
        return boxes[-1][1:]

    n = int(duration * MASK_FPS) + 2
    for fi in range(n):
        cx, cy, bw, bh = box_at(fi / MASK_FPS)
        a = max(bw / 2 * 1.5, 0.06)   # padded semi-axes + feather floor
        b = max(bh / 2 * 1.5, 0.06)
        d = ((xs - cx) / a) ** 2 + ((ys - cy) / b) ** 2
        alpha = np.clip((1.6 - d) / 0.6, 0.0, 1.0)  # soft feather band
        img = (alpha * 255).astype(np.uint8)
        Image.fromarray(img, "L").save(mask_dir / f"{fi:04d}.png")
    return str(mask_dir)


def _ass_hex(c: "str | None") -> "str | None":
    """ASS &HBBGGRR& -> #RRGGBB for the engine."""
    if not c:
        return None
    h = c.strip("&").lstrip("H")
    if len(h) == 8:
        h = h[2:]
    return f"#{h[4:6]}{h[2:4]}{h[0:2]}"


def _engine_overlay(transcript: Transcript, start: float, end: float,
                    cap: dict, out) -> "Path | None":
    """Browser-grade caption overlay via the Revideo engine (docs/15
    13b). Returns the alpha .mov, or None -> caller falls back to ASS.
    Skips styles the engine scene doesn't cover yet (karaoke, boxes)."""
    import json as _json
    import shutil as _shutil
    import subprocess as _sp

    engine = Path(__file__).resolve().parents[3] / "engine"
    if not (engine / "render.mjs").exists() or not _shutil.which("node"):
        return None
    if cap.get("animation") == "karaoke" or cap.get("back_box"):
        return None
    words = [{"word": w.word, "start": w.start, "end": w.end}
             for seg in transcript.segments for w in seg.words
             if w.start >= start - 0.2 and w.end <= end + 0.2]
    if not words:
        return None
    pos_y = {"low": 560, "mid": 160, "high": -520}.get(
        cap.get("position", "low"), 560)
    job = {
        "words": words, "clipStart": start, "duration": end - start,
        "width": 1080, "height": 1920,
        "outFile": f"{out.stem}_cap.mov", "outDir": str(out.parent),
        "preset": {
            "font": cap.get("font", "Arial"),
            "size": cap.get("size", 90),
            "uppercase": bool(cap.get("uppercase")),
            "fill": _ass_hex(cap.get("fill")) or "#FFFFFF",
            "keyword": _ass_hex((cap.get("keyword_colors") or [None])[0])
            or "#FFE500",
            "stroke": max(2, int(cap.get("outline", 5)) + 4),
            "animation": cap.get("animation", "none"),
            "grouping": cap.get("grouping", 3),
            "y": pos_y,
        },
    }
    job_path = out.parent / f".{out.stem}_capjob.json"
    job_path.write_text(_json.dumps(job))
    try:
        proc = _sp.run(["node", "render.mjs", str(job_path)],
                       cwd=engine, capture_output=True, text=True,
                       timeout=max(120, (end - start) * 4))
        if proc.returncode != 0:
            log.warning("caption engine failed: %s", proc.stderr[-300:])
            return None
        mov = out.parent / f"{out.stem}_cap.mov"
        return mov if mov.exists() else None
    except Exception as e:
        log.warning("caption engine error: %s", e)
        return None
    finally:
        job_path.unlink(missing_ok=True)


def _render_segment(lib: VideoLibrary, transcript: Transcript,
                    start: float, end: float, out: Path, hook: str,
                    crop_x_offset: int = 0, layout: str = "crop",
                    caption_style: str = "",
                    effects: "dict | None" = None,
                    meta: "VideoMeta | None" = None,
                    template: str = "",
                    caption_preset: str = "",
                    color_preset: str = "") -> str:
    """Trim + layout framing (docs/11) + subtitles + loudnorm → one MP4.
    Identical encode settings across segments so concat can stream-copy.
    Returns the layout actually used (stack may fall back to blur)."""
    from .audio import _has_audio_stream

    duration = end - start
    effects = effects or {}
    caption_style = (caption_style
                     or config.runtime_settings()["caption_style_default"])
    if meta is None:
        meta = VideoMeta.model_validate(lib.read_json(lib.meta))

    from .. import presets as presets_mod
    from .. import templates as tpl_mod
    look = tpl_mod.resolve(template) if template and template != "custom" else None
    cap_params = None
    if caption_preset:
        cap_params = presets_mod.captions().get(caption_preset)
    if cap_params is None and look:
        cap_params = look.get("captions")
    grade_params = None
    if color_preset:
        grade_params = presets_mod.colors().get(color_preset)
    if grade_params is None and look:
        grade_params = look.get("grade")

    motion = presets_mod.motions().get(effects.get("motion") or "")
    want_punch = (motion["punch"] if motion
                  else bool(effects.get("punch_zoom")))
    punch_times = (punch_times_from_signals(lib, start, end)
                   if want_punch else [])

    translations = None
    lang = effects.get("caption_lang")
    if lang:
        from .. import subtitles as subs
        from ..llm import adapter
        groups = subs.caption_groups(transcript, start, end, caption_style)
        texts = [" ".join(w.word for w in g) for g in groups]
        translations = adapter.translate_captions(
            lib, f"{start:.1f}-{end:.1f}", texts, lang)

    # the ass file must exist before graph construction; the stack
    # fallback may change layout, so build ass AFTER resolving it
    ass_path = out.with_suffix(".ass")
    ass_arg = str(ass_path).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
    base_zoom = (motion["base_zoom"] if motion
                 else (look.get("motion") or {}).get("base_zoom", 0.06)
                 if look else 0.06)
    follow_x = None
    tracked_boxes = None
    if effects.get("subject_follow") and layout == "crop":
        from .. import sam3
        tracked_boxes = sam3.subject_boxes(lib, meta, start, end)
        if tracked_boxes:
            follow_x = follow_x_expr(tracked_boxes, meta)
            if follow_x:
                log.info("subject-follow reframe active (%d points)",
                         len(tracked_boxes))
    graph, layout, is_complex = _layout_graph(
        layout, meta, lib, start, end, crop_x_offset, ass_arg,
        punch_times=punch_times, base_zoom=base_zoom, follow_x=follow_x,
        pulse=motion["pulse"] if motion else 0.0,
        shake=int(motion["shake"]) if motion else 0)
    if config.runtime_settings()["progress_bar"]:
        # animated progress bar along the bottom edge (pro package staple)
        pb = (look.get("progress") or {}) if look else {}
        pb_c, pb_h = pb.get("color", "0xFFC800"), pb.get("height", 10)
        bar = (f",drawbox=y=ih-{pb_h}:x=0:h={pb_h}:"
               f"w='iw*t/{duration:.3f}':color={pb_c}@0.9:t=fill")
        graph = graph + bar if not is_complex else graph.replace(
            "[v]", bar + "[v]", 1) if graph.endswith("[v]") else graph
    cap_overlay = None
    if cap_params and translations is None:
        cap_overlay = _engine_overlay(transcript, start, end,
                                      cap_params, out)
        if cap_overlay:
            log.info("captions via engine overlay: %s", cap_overlay.name)
    ass_path.write_text(
        subtitles.build_ass(transcript, start, end, hook, layout=layout,
                            caption_style=caption_style,
                            translations=translations,
                            template_captions=cap_params,
                            captions_off=cap_overlay is not None))

    ffmpeg_bin, ffprobe_bin = config.ffmpeg_paths()
    has_audio = _has_audio_stream(ffprobe_bin, str(lib.source))
    music = _pick_music(effects.get("music"), seed=out.name)

    # audio graph (docs/13+15): voice-polish preset chain on the speech
    # track, optional edge-tts dub REPLACING the speech, music bed
    # ducked under speech via sidechaincompress
    ap = presets_mod.audio().get(effects.get("audio") or "clean")
    sp_chain = f"{(ap or {}).get('chain', 'afftdn=nr=12')},{config.LOUDNORM}"

    dub_path = None
    if effects.get("dub_lang"):
        from .. import dub as dub_mod
        dub_path = dub_mod.build_dub(
            lib, transcript, start, end, effects["dub_lang"],
            out.parent / f".{out.stem}_dub.wav",
            gender=effects.get("dub_voice") or "male",
            style=effects.get("dub_style") or "default")
        if dub_path:
            log.info("voice dub active: %s", effects["dub_lang"])
    # the speech source: the dub (input added in cmd()) or [0:a]
    sp_src = "[DUBIN]" if dub_path else "[0:a]"
    speech_avail = has_audio or bool(dub_path)

    if speech_avail and music:
        agraph = (
            f";{sp_src}{sp_chain},"
            f"asplit=2[sp][spkey]"
            f";[1:a]volume={config.MUSIC_VOLUME}[mu]"
            f";[mu][spkey]sidechaincompress=threshold=0.02:ratio=12"
            f":attack=20:release=350[md]"
            f";[sp][md]amix=inputs=2:duration=first:dropout_transition=3,"
            f"alimiter=limit=0.95[aout]"
        )
    elif speech_avail:
        agraph = f";{sp_src}{sp_chain}[aout]"
    elif music:
        agraph = (f";[1:a]volume={config.MUSIC_VOLUME},"
                  f"atrim=duration={duration:.3f},{config.LOUDNORM}[aout]")
    else:
        agraph = ""

    if not is_complex:
        graph = f"[0:v]{graph}"  # unify: everything is a complex graph now

    # SAM3 mask effects (docs/13 Pillar B, box-driven): a feathered
    # ellipse follows the tracked subject; background is blurred and/or
    # dimmed, subject stays untouched. Upgrades to pixel-perfect masks
    # when the GPU service implements them (spec in docs/10).
    mask_dir = None
    if effects.get("spotlight") or effects.get("bg_blur"):
        from .. import sam3
        boxes = (tracked_boxes if tracked_boxes is not None
                 else sam3.subject_boxes(lib, meta, start, end))
        if boxes:
            mask_dir = _write_mask_seq(boxes, duration, out)
    if mask_dir:
        mi = 2 if music else 1
        chain = ""
        if effects.get("bg_blur"):
            chain += "boxblur=20:2,"
        if effects.get("spotlight"):
            chain += "lutyuv=y=val*0.45,"
        prefix = (
            f"[0:v]split=2[fx_a][fx_b];"
            f"[fx_b]{chain.rstrip(',')}[fx_bg];"
            f"[{mi}:v]scale={meta.width}:{meta.height},format=gray[fx_m];"
            f"[fx_a][fx_m]alphamerge[fx_fg];"
            f"[fx_bg][fx_fg]overlay[vfx];"
        )
        graph = prefix + graph.replace("[0:v]", "[vfx]", 1)

    if grade_params:
        g = grade_params
        gf = []
        if (any(abs(g.get(k, 1.0) - 1.0) > 0.01
                for k in ("contrast", "saturation", "gamma"))
                or abs(g.get("brightness", 0)) > 0.005):
            gf.append(f"eq=contrast={g.get('contrast', 1.0)}"
                      f":saturation={g.get('saturation', 1.0)}"
                      f":gamma={g.get('gamma', 1.0)}"
                      f":brightness={g.get('brightness', 0)}")
        w = g.get("warmth", 0)
        cb = []
        if abs(w) > 0.01:
            cb.append(f"rm={w * 0.3:.3f}:bm={-w * 0.3:.3f}")
        if g.get("sh_cool", 0) > 0.01:  # teal shadows
            cb.append(f"bs={g['sh_cool']:.3f}:rs={-g['sh_cool'] * 0.5:.3f}")
        if g.get("hi_warm", 0) > 0.01:  # warm highlights (skin pop)
            cb.append(f"rh={g['hi_warm']:.3f}:bh={-g['hi_warm'] * 0.6:.3f}")
        if cb:
            gf.append("colorbalance=" + ":".join(cb))
        if g.get("grain", 0) > 0:
            gf.append(f"noise=alls={int(g['grain'])}:allf=t")
        if g.get("vignette"):
            gf.append("vignette=PI/4.6")
        if gf:
            graph = graph.replace("[0:v]", "[0:v]" + ",".join(gf) + ",", 1)

    def cmd(encoder: str) -> list[str]:
        video_opts = (["-c:v", encoder, "-b:v", config.RENDER_BITRATE]
                      if encoder == "h264_videotoolbox"
                      else ["-c:v", encoder, "-crf", config.LIBX264_CRF,
                            "-preset", "slow"])
        inputs = ["-ss", f"{start:.3f}", "-t", f"{duration:.3f}",
                  "-i", str(lib.source)]
        if music:
            inputs += ["-stream_loop", "-1", "-i", str(music)]
        if mask_dir:
            inputs += ["-framerate", str(MASK_FPS),
                       "-i", f"{mask_dir}/%04d.png"]
        if cap_overlay:
            inputs += ["-i", str(cap_overlay)]
        if dub_path:
            inputs += ["-i", str(dub_path)]
        ag = agraph
        if dub_path:
            di = (1 + (1 if music else 0) + (1 if mask_dir else 0)
                  + (1 if cap_overlay else 0))
            ag = ag.replace("[DUBIN]", f"[{di}:a]")
        full = (graph if graph.endswith("[v]") else graph + "[v]") + ag
        if cap_overlay:
            ci = 1 + (1 if music else 0) + (1 if mask_dir else 0)
            full = full.replace(
                "[v]", "[precap]", 1) + (
                f";[precap][{ci}:v]overlay=0:0:shortest=0[v]")
        maps = ["-map", "[v]"]
        audio_opts: list[str] = ["-an"]
        if agraph:
            maps += ["-map", "[aout]"]
            audio_opts = ["-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
        return [
            ffmpeg_bin, "-y", "-v", "error", *inputs,
            "-filter_complex", full, *maps, *audio_opts, *video_opts,
            "-r", "30", "-movflags", "+faststart",
            str(out),
        ]

    try:
        _run_ffmpeg(cmd(config.VIDEO_ENCODER))
    except RuntimeError:
        _run_ffmpeg(cmd("libx264"))
    finally:
        if mask_dir:
            import shutil
            shutil.rmtree(mask_dir, ignore_errors=True)
        if cap_overlay:
            cap_overlay.unlink(missing_ok=True)
        if dub_path:
            dub_path.unlink(missing_ok=True)
    return layout


def render_clip(lib: VideoLibrary, meta: VideoMeta, transcript: Transcript,
                verdict: ClipVerdict, start: float, end: float,
                index: int, crop_x_offset: int = 0,
                layout: str = "crop", caption_style: str = "",
                effects: "dict | None" = None,
                template: str = "", caption_preset: str = "",
                color_preset: str = "") -> str:
    if meta.rights_status == "analysis_only":
        raise RightsError(
            "video is analysis_only — rendering and export are not permitted")

    duration = end - start
    name = f"clip_{index:02d}_{_slug(verdict.clip_type)}_{duration:.0f}s.mp4"
    out = lib.clips_dir / name
    layout = _render_segment(lib, transcript, start, end, out, verdict.hook,
                             crop_x_offset, layout=layout,
                             caption_style=caption_style, effects=effects,
                             meta=meta, template=template,
                             caption_preset=caption_preset,
                             color_preset=color_preset)

    sidecar = lib.clips_dir / f"clip_{index:02d}.json"
    sidecar.write_text(json.dumps({
        "clip_id": f"clip_{index:02d}",
        "video_id": lib.video_id,
        "start": round(start, 2), "end": round(end, 2),
        "clip_type": verdict.clip_type,
        "score": verdict.score,
        "hook": verdict.hook,
        "caption": verdict.caption,
        "title_suggestion": verdict.title_suggestion,
        "reason": verdict.reason,
        "format": "9:16",
        "layout": layout,
        "crop_x_offset": crop_x_offset,
        "subtitle_style": "viral_bold",
        "output": name,
        "rendered_at": datetime.now().isoformat(timespec="seconds"),
    }, indent=2))
    return str(out)


def render_plan(lib: VideoLibrary, meta: VideoMeta, transcript: Transcript,
                plan: dict, clips_by_id: dict[int, dict],
                signals=None) -> list[str]:
    """Phase 7b (docs/09): render a content plan.
    compilation → segments rendered uniformly then concat-copied into ONE
    MP4 (hard cuts, hook card on the first beat). series → one MP4 per part
    with "PART n:" hooks. Returns output paths."""
    if meta.rights_status == "analysis_only":
        raise RightsError(
            "video is analysis_only — rendering and export are not permitted")

    ffmpeg_bin, _ = config.ffmpeg_paths()
    seg_paths: list[Path] = []
    n_parts = len(plan["segments"])
    for i, seg in enumerate(plan["segments"]):
        clip = clips_by_id.get(seg["clip_id"])
        if not clip:
            continue
        # clamp the beat inside its clip; keep beats sane (3s minimum)
        start = max(clip["start_time"], float(seg["start"]))
        end = min(clip["end_time"], float(seg["end"]))
        if end - start < 3.0:
            start, end = clip["start_time"], clip["end_time"]
        crop_x = 0
        if signals is not None:
            crop_x = subject_crop_offset(signals, meta, start, end)
        if plan["kind"] == "series":
            hook = f"PART {i + 1}/{n_parts}: {clip.get('hook') or plan['hook']}"
        else:
            hook = plan["hook"] if i == 0 else ""
        seg_out = lib.clips_dir / f"plan_{plan['id']}_seg{i:02d}.mp4"
        _render_segment(lib, transcript, start, end, seg_out, hook, crop_x,
                        layout=clip.get("layout", "crop"),
                        caption_style=clip.get("caption_style", ""),
                        effects=clip.get("effects"),
                        meta=meta)
        seg_paths.append(seg_out)

    if not seg_paths:
        raise RuntimeError("plan had no renderable segments")

    if plan["kind"] == "series":
        finals = []
        for i, p in enumerate(seg_paths):
            final = lib.clips_dir / (
                f"plan_{plan['id']}_{_slug(plan['category_slug'])}"
                f"_part{i + 1}.mp4")
            p.rename(final)
            finals.append(str(final))
        return finals

    # compilation: crossfade between beats (docs/13); falls back to
    # hard-cut concat when xfade prerequisites fail
    out = lib.clips_dir / (
        f"plan_{plan['id']}_{_slug(plan['category_slug'])}_compilation.mp4")
    try:
        _xfade_combine(seg_paths, out)
    except RuntimeError:
        concat_list = lib.clips_dir / f"plan_{plan['id']}_concat.txt"
        concat_list.write_text(
            "".join(f"file '{p}'\n" for p in seg_paths))
        _run_ffmpeg([
            ffmpeg_bin, "-y", "-v", "error", "-f", "concat", "-safe", "0",
            "-i", str(concat_list), "-c", "copy",
            "-movflags", "+faststart", str(out),
        ])
        concat_list.unlink(missing_ok=True)
    for p in seg_paths:
        p.unlink(missing_ok=True)
        p.with_suffix(".ass").unlink(missing_ok=True)
    return [str(out)]


def _xfade_combine(segs: "list[Path]", out: Path) -> None:
    """Crossfade N uniformly-encoded segments (video xfade + acrossfade)."""
    import json as _json

    ffmpeg_bin, ffprobe_bin = config.ffmpeg_paths()
    if len(segs) < 2:
        raise RuntimeError("nothing to crossfade")
    durs = []
    has_audio = True
    for s in segs:
        info = _json.loads(subprocess.run(
            [ffprobe_bin, "-v", "error", "-print_format", "json",
             "-show_format", "-show_streams", str(s)],
            capture_output=True, text=True, check=True).stdout)
        durs.append(float(info["format"]["duration"]))
        if not any(st["codec_type"] == "audio" for st in info["streams"]):
            has_audio = False
    if not has_audio:
        raise RuntimeError("silent segments — xfade audio chain impossible")

    fd = config.PLAN_XFADE_SEC
    vparts, aparts = [], []
    voff = 0.0
    vprev, aprev = "[0:v]", "[0:a]"
    for i in range(1, len(segs)):
        voff += durs[i - 1] - fd
        vout = f"[v{i}]" if i < len(segs) - 1 else "[v]"
        aout = f"[a{i}]" if i < len(segs) - 1 else "[aout]"
        vparts.append(f"{vprev}[{i}:v]xfade=transition=fade"
                      f":duration={fd}:offset={voff:.3f}{vout}")
        aparts.append(f"{aprev}[{i}:a]acrossfade=d={fd}{aout}")
        vprev, aprev = vout, aout
    graph = ";".join(vparts + aparts)
    inputs = []
    for s in segs:
        inputs += ["-i", str(s)]
    _run_ffmpeg([
        ffmpeg_bin, "-y", "-v", "error", *inputs,
        "-filter_complex", graph, "-map", "[v]", "-map", "[aout]",
        "-c:v", config.VIDEO_ENCODER, "-b:v", config.RENDER_BITRATE,
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-r", "30", "-movflags", "+faststart", str(out),
    ])
