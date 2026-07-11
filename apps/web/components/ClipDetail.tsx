"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  Check,
  Download,
  Languages,
  LayoutTemplate,
  Lock,
  Music2,
  Palette,
  Pause,
  Play,
  RefreshCw,
  Trash2,
  Type,
  X,
  Zap,
  type LucideIcon,
} from "lucide-react";
import { api, assColor, AudioPreset, CaptionPreset, Clip, ColorPreset, fmtTime, MotionPreset, Transcript } from "@/lib/api";
import { cat } from "@/lib/categories";
import ScoreRing from "@/components/ScoreRing";
import { useToast } from "@/components/Toast";

type Word = { word: string; start: number; end: number };

// mirrors subtitles.py grouping for the caption preview
function captionLines(words: Word[], per: number): Word[][] {
  const lines: Word[][] = [];
  for (let i = 0; i < words.length; i += per) lines.push(words.slice(i, i + per));
  return lines;
}

const LAYOUTS = ["crop", "blur", "headline", "stack"] as const;
const CAP_STYLES = ["hormozi", "karaoke", "minimal"] as const;
const TABS = ["edit", "style", "info"] as const;
const MOODS = ["off", "chill", "upbeat", "tense", "emotional"] as const;
// user's target markets: source is English, output Nepali or English
const LANGS: [string, string][] = [
  ["ne", "नेपाली"],
  ["en", "English"],
];

// docs/12: section header = lucide icon + uppercase kicker
function Kicker({ icon: Icon, label }: { icon: LucideIcon; label: string }) {
  return (
    <span className="flex items-center gap-1.5 text-xs font-medium uppercase tracking-wide text-neutral-500">
      <Icon size={12} strokeWidth={2.25} />
      {label}
    </span>
  );
}

// docs/12: booleans are switches, never native checkboxes
function Switch({
  on,
  onChange,
  disabled = false,
}: {
  on: boolean;
  onChange?: (v: boolean) => void;
  disabled?: boolean;
}) {
  return (
    <button
      role="switch"
      aria-checked={on}
      disabled={disabled}
      onClick={() => onChange?.(!on)}
      className={`relative h-5 w-9 shrink-0 rounded-full transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-amber-500 ${
        on ? "bg-amber-500" : "bg-neutral-700"
      } ${disabled ? "cursor-not-allowed opacity-40" : "hover:brightness-110"}`}
    >
      <span
        className={`absolute top-0.5 left-0 h-4 w-4 rounded-full bg-white shadow transition-transform ${
          on ? "translate-x-[18px]" : "translate-x-0.5"
        }`}
      />
    </button>
  );
}

const pill = (active: boolean) =>
  `rounded-md border px-1 py-1.5 text-[11px] capitalize transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-amber-500 ${
    active
      ? "border-amber-500 bg-amber-500/10 text-amber-300"
      : "border-neutral-800 text-neutral-400 hover:border-neutral-600 hover:text-neutral-200"
  }`;

// The selected clip's workbench (docs/12): device-frame 9:16 canvas,
// scrubber with word-snap trim handles, Edit/Style/Info tabs, and
// decision actions pinned outside the tabs.
export default function ClipDetail({
  clip,
  renderAllowed,
  onChanged,
  wordTimes = [],
  transcript = null,
}: {
  clip: Clip;
  renderAllowed: boolean;
  onChanged: () => void;
  wordTimes?: number[];
  transcript?: Transcript | null;
}) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const trackRef = useRef<HTMLDivElement>(null);
  const [playing, setPlaying] = useState(false);
  const [now, setNow] = useState(0);
  const [tab, setTab] = useState<(typeof TABS)[number]>("edit");
  const [hook, setHook] = useState(clip.hook);
  const [caption, setCaption] = useState(clip.caption);
  const [start, setStart] = useState(clip.start_time);
  const [end, setEnd] = useState(clip.end_time);
  const [layout, setLayout] = useState(clip.layout || "crop");
  const [capStyle, setCapStyle] = useState(clip.caption_style || "hormozi");
  const [effects, setEffects] = useState(clip.effects || {});
  const [busy, setBusy] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  // live effects preview (docs/13): music bed, punch pulse, translations
  const musicRef = useRef<HTMLAudioElement>(null);
  const [punched, setPunched] = useState(false);
  const [demoT, setDemoT] = useState<number | null>(null);
  const [translations, setTranslations] = useState<string[] | null>(null);
  const [translating, setTranslating] = useState(false);
  const [capPresets, setCapPresets] = useState<Record<string, CaptionPreset>>({});
  const [colorPresets, setColorPresets] = useState<Record<string, ColorPreset>>({});
  const [motionPresets, setMotionPresets] = useState<Record<string, MotionPreset>>({});
  const [audioPresets, setAudioPresets] = useState<Record<string, AudioPreset>>({});
  const [voiceStyles, setVoiceStyles] = useState<Record<string, { label: string }>>({});
  const auditionRef = useRef<HTMLAudioElement | null>(null);
  const webAudio = useRef<{
    ctx: AudioContext;
    src: MediaElementAudioSourceNode;
    nodes: AudioNode[];
  } | null>(null);

  const [auditioning, setAuditioning] = useState(false);
  const dubRef = useRef<HTMLAudioElement>(null);
  const [dubUrl, setDubUrl] = useState<string | null>(null);
  const [dubBuilding, setDubBuilding] = useState(false);

  // the canvas speaks the dub: fetch the clip's actual dubbed track
  // (cached server-side) and swap it in for the original voice
  useEffect(() => {
    const lang = effects.dub_lang;
    if (!lang) {
      setDubUrl(null);
      setDubBuilding(false);
      if (videoRef.current) videoRef.current.muted = false;
      return;
    }
    let dead = false;
    setDubBuilding(true);
    setDubUrl(null);
    fetch(
      `/api/clips/${clip.id}/dub-audio?lang=${lang}&gender=${
        effects.dub_voice || "male"
      }&style=${effects.dub_style || "default"}`,
    )
      .then((r) => (r.ok ? r.blob() : Promise.reject()))
      .then((blob) => {
        if (!dead) setDubUrl(URL.createObjectURL(blob));
      })
      .catch(() => {
        if (!dead) toast("dub build failed — check network", "err");
      })
      .finally(() => {
        if (!dead) setDubBuilding(false);
      });
    return () => {
      dead = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [effects.dub_lang, effects.dub_voice, effects.dub_style, clip.id]);

  // keep the dub track in lockstep with the canvas
  useEffect(() => {
    const v = videoRef.current;
    const d = dubRef.current;
    if (!v) return;
    if (dubUrl && d) {
      v.muted = true;
      if (playing) {
        d.currentTime = Math.max(0, v.currentTime - start);
        d.play().catch(() => {});
      } else {
        d.pause();
      }
    } else {
      v.muted = false;
    }
  }, [dubUrl, playing, start]);
  const audition = (lang: string, gender: string, style: string) => {
    auditionRef.current?.pause();
    setAuditioning(true);
    const a = new Audio(
      `/api/dub-preview?lang=${lang}&gender=${gender}&style=${style}`,
    );
    auditionRef.current = a;
    a.onended = () => setAuditioning(false);
    setTimeout(() => setAuditioning(false), 8000); // never stick
    a.onerror = () => {
      setAuditioning(false);
      toast("voice service unreachable", "err");
    };
    a.play().catch(() => {
      setAuditioning(false);
      toast("voice sample blocked — click again", "err");
    });
  };

  // warm the default voice samples so the first audition is instant
  useEffect(() => {
    if (tab !== "style") return;
    for (const l of ["ne", "en"])
      fetch(`/api/dub-preview?lang=${l}&gender=male&style=default`).catch(
        () => {},
      );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab]);

  // voice-polish preview: route the canvas audio through a WebAudio
  // approximation of the ffmpeg chain (docs/15)
  const applyPolishPreview = (name: string) => {
    const v = videoRef.current;
    if (!v) return;
    if (!webAudio.current) {
      const ctx = new AudioContext();
      webAudio.current = {
        ctx,
        src: ctx.createMediaElementSource(v),
        nodes: [],
      };
    }
    const { ctx, src, nodes } = webAudio.current;
    ctx.resume();
    src.disconnect();
    nodes.forEach((n) => n.disconnect());
    const chain: AudioNode[] = [];
    const biquad = (type: BiquadFilterType, f: number, gain = 0, q = 1) => {
      const n = ctx.createBiquadFilter();
      n.type = type;
      n.frequency.value = f;
      n.gain.value = gain;
      n.Q.value = q;
      chain.push(n);
    };
    if (name === "podcast_pro") {
      biquad("highpass", 90);
      biquad("peaking", 3200, 2.5, 1.4);
      const c = ctx.createDynamicsCompressor();
      c.threshold.value = -18;
      c.ratio.value = 3;
      chain.push(c);
    } else if (name === "deep") {
      biquad("lowshelf", 110, 4);
    } else if (name === "bright") {
      biquad("peaking", 7800, 3, 1.5);
    } else if (name === "radio") {
      biquad("highpass", 280);
      biquad("lowpass", 3600);
      const c = ctx.createDynamicsCompressor();
      c.threshold.value = -20;
      c.ratio.value = 6;
      chain.push(c);
    }
    let prev: AudioNode = src;
    for (const n of chain) {
      prev.connect(n);
      prev = n;
    }
    prev.connect(ctx.destination);
    webAudio.current.nodes = chain;
  };
  const [capPreset, setCapPreset] = useState(clip.caption_preset || "");
  const [colorPreset, setColorPreset] = useState(clip.color_preset || "");

  useEffect(() => {
    api.presets().then((d) => {
      setCapPresets(d.captions);
      setColorPresets(d.colors);
      setMotionPresets(d.motions ?? {});
      setAudioPresets(d.audio ?? {});
      setVoiceStyles((d as { voices?: Record<string, { label: string }> }).voices ?? {});
    }).catch(() => {});
  }, []);
  useEffect(() => {
    setCapPreset(clip.caption_preset || "");
    setColorPreset(clip.color_preset || "");
  }, [clip.id, clip.caption_preset, clip.color_preset]);

  const savePreset = async (delta: { caption_preset?: string; color_preset?: string }) => {
    if (delta.caption_preset !== undefined) setCapPreset(delta.caption_preset);
    if (delta.color_preset !== undefined) setColorPreset(delta.color_preset);
    try {
      await api.feedback(clip.id, "edited", delta);
      onChanged();
    } catch (e) {
      toast(String(e), "err");
    }
  };

  // CSS filter simulating a color preset (docs/15) — used on preview + chips
  const gradeCss = (g?: ColorPreset) =>
    g
      ? `contrast(${g.contrast ?? 1}) saturate(${g.saturation ?? 1}) brightness(${g.gamma ?? 1}) sepia(${Math.max(0, g.warmth ?? 0) * 0.9})`
      : "none";
  const toast = useToast();

  // scrubber domain: clip window ±8s so trim handles can grow the window
  const dStart = Math.max(0, clip.start_time - 8);
  const dEnd = clip.end_time + 8;
  const pct = (t: number) =>
    Math.max(0, Math.min(100, ((t - dStart) / (dEnd - dStart)) * 100));

  useEffect(() => {
    setHook(clip.hook);
    setCaption(clip.caption);
    setStart(clip.start_time);
    setEnd(clip.end_time);
    setLayout(clip.layout || "crop");
    setCapStyle(clip.caption_style || "hormozi");
    setEffects(clip.effects || {});
    setConfirmDelete(false);
    setPlaying(false);
    setNow(clip.start_time);
    const v = videoRef.current;
    if (v) {
      v.pause();
      v.currentTime = clip.start_time;
    }
    musicRef.current?.pause();
  }, [clip.id, clip.hook, clip.caption, clip.start_time, clip.end_time]);

  // live motion preview (docs/15): the canvas simulates the active
  // motion preset — base push, beat pulse, handheld shake — while
  // playing, and runs a short demo when a preset is picked while paused
  const activeMotion: MotionPreset | undefined =
    motionPresets[effects.motion || ""] ??
    (effects.punch_zoom
      ? { label: "", punch: true, base_zoom: 0.06 }
      : motionPresets["slow_push"]);

  const demoRaf = useRef(0);
  const runMotionDemo = () => {
    cancelAnimationFrame(demoRaf.current);
    const t0 = performance.now();
    const tick = () => {
      const el = (performance.now() - t0) / 1000;
      if (el >= 1.6) {
        setDemoT(null);
        return;
      }
      setDemoT(el);
      demoRaf.current = requestAnimationFrame(tick);
    };
    demoRaf.current = requestAnimationFrame(tick);
  };

  const motionTransform = (() => {
    if (layout !== "crop" || !activeMotion) return "";
    const mt = playing ? now - start : demoT;
    if (mt === null || mt < 0) return "";
    const dur = Math.max(0.1, end - start);
    const prog = playing ? Math.min(mt / dur, 1) : Math.min(mt / 1.6, 1);
    let z = 1 + (activeMotion.base_zoom ?? 0) * prog;
    z += (activeMotion.pulse ?? 0) * Math.sin(mt * 2.6) ** 2;
    if (punched) z *= 1.13;
    const sPx = (activeMotion.shake ?? 0) * 0.32; // 340px preview scale
    const sx = sPx
      ? sPx * Math.sin(mt * 12.7) + sPx * 0.6 * Math.sin(mt * 7.9)
      : 0;
    const sy = sPx
      ? sPx * 0.8 * Math.sin(mt * 11.3) + sPx * 0.5 * Math.sin(mt * 6.1)
      : 0;
    if (sPx) z += 0.02; // jitter headroom, mirrors the render
    return `scale(${z.toFixed(4)}) translate(${sx.toFixed(1)}px, ${sy.toFixed(1)}px)`;
  })();

  useEffect(() => {
    const punchOn = activeMotion?.punch || effects.punch_zoom;
    if (!playing || !punchOn || layout !== "crop") return;
    const iv = setInterval(() => {
      setPunched(true);
      setTimeout(() => setPunched(false), 350);
    }, 3500);
    return () => {
      clearInterval(iv);
      setPunched(false);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, effects.punch_zoom, effects.motion, layout]);

  // keep the music bed in lockstep with playback + mood changes
  useEffect(() => {
    const m = musicRef.current;
    if (!m) return;
    if (playing && effects.music) {
      m.volume = 0.22;
      m.play().catch(() => {});
    } else {
      m.pause();
    }
  }, [effects.music, playing]);

  // translated caption preview — same server cache the render uses,
  // so the Claude call is paid once
  useEffect(() => {
    const lang = effects.caption_lang;
    if (!lang) {
      setTranslations(null);
      setTranslating(false);
      return;
    }
    let dead = false;
    setTranslating(true);
    setTranslations(null);
    fetch(`/api/clips/${clip.id}/translations?lang=${lang}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (!dead) setTranslations(d?.texts ?? null);
      })
      .catch(() => {})
      .finally(() => {
        if (!dead) setTranslating(false);
      });
    return () => {
      dead = true;
    };
  }, [effects.caption_lang, clip.id, capStyle]);

  const snap = (v: number) => {
    if (!wordTimes.length) return Math.round(v * 100) / 100;
    let best = v;
    let bestDist = 1.5;
    for (const t of wordTimes) {
      const d = Math.abs(t - v);
      if (d < bestDist) {
        best = Math.round(t * 100) / 100;
        bestDist = d;
      }
      if (t > v + 1.5) break;
    }
    return Math.round(best * 100) / 100;
  };

  const lines = useMemo(() => {
    if (!transcript) return [];
    const words: Word[] = [];
    for (const seg of transcript.segments)
      for (const w of seg.words)
        if (w.start >= start - 0.2 && w.end <= end + 0.2) words.push(w);
    return captionLines(
      words,
      capStyle === "hormozi" ? 2 : capStyle === "minimal" ? 4 : 3,
    );
  }, [transcript, start, end, capStyle]);

  const activeLine =
    playing || now > start
      ? lines.find(
          (l) => now >= l[0].start - 0.15 && now <= l[l.length - 1].end + 0.15,
        )
      : lines[0];

  const showHookCard =
    clip.hook && now < start + 2.5 && layout !== "headline";

  const togglePlay = () => {
    const v = videoRef.current;
    if (!v) return;
    const m = musicRef.current;
    if (playing) {
      v.pause();
      m?.pause();
      setPlaying(false);
      return;
    }
    if (v.currentTime < start || v.currentTime >= end) v.currentTime = start;
    v.play();
    if (m) {
      m.volume = 0.22; // MUSIC_VOLUME — render ducks it under speech
      m.currentTime = 0;
      m.play().catch(() => {}); // no files for this mood → silent
    }
    setPlaying(true);
    const tick = () => {
      setNow(v.currentTime);
      if (v.currentTime >= end) {
        v.pause();
        musicRef.current?.pause();
        setPlaying(false);
        return;
      }
      if (!v.paused) requestAnimationFrame(tick);
      else {
        musicRef.current?.pause();
        setPlaying(false);
      }
    };
    requestAnimationFrame(tick);
  };

  // Space plays/pauses (triage keyboard set)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (document.activeElement?.tagName ?? "").toLowerCase();
      if (tag === "input" || tag === "textarea" || tag === "button") return;
      if (e.key === " ") {
        e.preventDefault();
        togglePlay();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  // ---- scrubber pointer logic (seek + trim handles) ----
  const timeAtPointer = (clientX: number) => {
    const rect = trackRef.current?.getBoundingClientRect();
    if (!rect) return start;
    const frac = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
    return dStart + frac * (dEnd - dStart);
  };

  const dragHandle = (which: "in" | "out") => (e: React.PointerEvent) => {
    e.preventDefault();
    e.stopPropagation();
    const move = (ev: PointerEvent) => {
      const t = timeAtPointer(ev.clientX);
      if (which === "in") setStart(Math.min(t, end - 3));
      else setEnd(Math.max(t, start + 3));
    };
    const up = (ev: PointerEvent) => {
      const t = timeAtPointer(ev.clientX);
      if (which === "in") setStart(snap(Math.min(t, end - 3)));
      else setEnd(snap(Math.max(t, start + 3)));
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  const seekTrack = (e: React.PointerEvent) => {
    const t = timeAtPointer(e.clientX);
    const v = videoRef.current;
    if (v) v.currentTime = t;
    setNow(t);
  };

  const act = async (fn: () => Promise<unknown>, label: string, ok?: string) => {
    setBusy(label);
    try {
      await fn();
      if (ok) toast(ok);
      onChanged();
    } catch (e) {
      toast(String(e), "err");
    } finally {
      setBusy("");
    }
  };

  const dirty =
    hook !== clip.hook ||
    caption !== clip.caption ||
    start !== clip.start_time ||
    end !== clip.end_time;

  const saveEdits = () =>
    act(
      () =>
        api.feedback(clip.id, "edited", {
          hook,
          caption,
          start_time: start,
          end_time: end,
        }),
      "save",
      "Edits saved",
    );

  const approve = () =>
    act(
      async () => {
        if (dirty)
          await api.feedback(clip.id, "edited", {
            hook,
            caption,
            start_time: start,
            end_time: end,
          });
        await api.render(clip.id);
      },
      "approve",
      "Approved — rendering in background",
    );

  const reject = () =>
    act(() => api.feedback(clip.id, "rejected"), "reject", "Rejected");
  const doDelete = () =>
    act(() => api.deleteClip(clip.id), "delete", "Clip deleted");

  const regen = async () => {
    setBusy("regen");
    try {
      const updated = await api.regenHook(clip.id);
      setHook(updated.hook);
      toast("New hook from Claude");
      onChanged();
    } catch (e) {
      toast(String(e), "err");
    } finally {
      setBusy("");
    }
  };

  const setAndSaveLayout = async (l: (typeof LAYOUTS)[number]) => {
    setLayout(l);
    try {
      await api.feedback(clip.id, "edited", { layout: l });
      onChanged();
    } catch (e) {
      toast(String(e), "err");
    }
  };

  const saveEffects = async (delta: Partial<Clip["effects"]>) => {
    const next = { ...effects, ...delta };
    setEffects(next);
    try {
      await api.feedback(clip.id, "edited", { effects: next });
      onChanged();
    } catch (e) {
      toast(String(e), "err");
    }
  };

  const setAndSaveCapStyle = async (cs: (typeof CAP_STYLES)[number]) => {
    setCapStyle(cs);
    try {
      await api.feedback(clip.id, "edited", { caption_style: cs });
      onChanged();
    } catch (e) {
      toast(String(e), "err");
    }
  };

  const rejected = clip.status === "rejected";
  const c = cat(clip.clip_type, clip.category_label);
  const breakdown = Object.entries(clip.score_breakdown ?? {});

  const input =
    "w-full rounded-md border border-neutral-700 bg-neutral-900 px-3 py-2 outline-none transition-colors focus:border-amber-500 focus-visible:ring-1 focus-visible:ring-amber-500";

  return (
    <div className="text-sm xl:grid xl:grid-cols-[minmax(0,1fr)_330px] xl:items-start xl:gap-6">
      <div className="space-y-3 rounded-xl border border-neutral-800/60 bg-neutral-950/60 p-4 xl:sticky xl:top-20">
      {/* device-frame canvas: the 9:16 boundary is always visible */}
      <div className="mx-auto w-full max-w-[340px] rounded-[2rem] border-4 border-neutral-800 bg-neutral-800 shadow-xl shadow-black/40">
        <div className="relative aspect-[9/16] overflow-hidden rounded-[1.72rem] bg-neutral-950">
          {layout === "blur" && (
            /* eslint-disable-next-line @next/next/no-img-element */
            <img
              src={`/api/clips/${clip.id}/thumbnail`}
              alt=""
              className="absolute inset-0 h-full w-full scale-125 object-cover opacity-60 blur-xl"
            />
          )}
          {layout === "headline" && clip.hook && (
            <div className="absolute left-3 right-3 top-[9%] z-10 text-center text-[18px] font-extrabold uppercase leading-tight text-white">
              {clip.hook}
            </div>
          )}
          <video
            ref={videoRef}
            src={`/api/videos/${clip.video_id}/file`}
            preload="metadata"
            className={`${
              layout === "crop"
                ? "h-full w-full object-cover"
                : layout === "headline"
                  ? "relative top-[30%] h-auto w-full object-contain"
                  : layout === "stack"
                    ? "h-1/2 w-full object-cover object-left"
                    : "relative top-1/2 h-auto w-full -translate-y-1/2 object-contain"
            }`}
            style={{
              filter: gradeCss(colorPresets[colorPreset]),
              transform: motionTransform || undefined,
              transition: punched ? "transform 130ms ease-out" : undefined,
            }}
            onLoadedMetadata={(e) => {
              e.currentTarget.currentTime = start;
            }}
            onClick={togglePlay}
          />
          {layout === "stack" && (
            <div className="pointer-events-none absolute inset-x-0 bottom-0 z-10 h-1/2 overflow-hidden border-t-2 border-neutral-950">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={`/api/clips/${clip.id}/thumbnail`}
                alt=""
                className="h-full w-full object-cover object-right"
              />
            </div>
          )}
          {showHookCard && (
            <div className="pointer-events-none absolute left-3 right-3 top-[10%] text-center">
              <span className="box-decoration-clone bg-black px-2 py-0.5 text-[14px] font-extrabold uppercase leading-snug text-white">
                {clip.hook}
              </span>
            </div>
          )}
          {activeLine && (
            <div
              className={`pointer-events-none absolute left-2 right-2 text-center leading-tight ${
                capStyle === "hormozi"
                  ? "bottom-[18%] text-[18px] font-black uppercase"
                  : capStyle === "minimal"
                    ? "bottom-[18%] text-[12px] font-semibold"
                    : "bottom-[18%] text-[16px] font-extrabold"
              }`}
              style={{
                textShadow:
                  "-2px -2px 0 #000, 2px -2px 0 #000, -2px 2px 0 #000, 2px 2px 0 #000, 0 3px 4px #000",
              }}
            >
              {(() => {
                const tr = translations?.[lines.indexOf(activeLine)];
                if (tr) {
                  // group-timed translated line, keyword = longest token
                  // (mirrors subtitles._translated_events)
                  const toks = tr.split(" ");
                  const ki = toks.reduce(
                    (best, x, xi) => (x.length > toks[best].length ? xi : best),
                    0,
                  );
                  return toks.map((t, i) => (
                    <span
                      key={i}
                      className={i === ki ? "text-amber-300" : "text-white"}
                    >
                      {capStyle === "hormozi" ? t.toUpperCase() : t}{" "}
                    </span>
                  ));
                }
                const cp = capPresets[capPreset];
                return activeLine.map((w, i, arr) => {
                  const keyword =
                    i ===
                    arr.reduce(
                      (best, x, xi) =>
                        x.word.length > arr[best].word.length ? xi : best,
                      0,
                    );
                  const lit =
                    cp?.animation === "karaoke"
                      ? now >= w.start && playing
                      : keyword;
                  const word = cp?.uppercase ? w.word.toUpperCase() : w.word;
                  return (
                    <span
                      key={i}
                      style={{
                        color: lit
                          ? assColor(cp?.keyword_colors?.[0])
                          : cp?.fill
                            ? assColor(cp.fill)
                            : "#fff",
                      }}
                    >
                      {word}{" "}
                    </span>
                  );
                });
              })()}
            </div>
          )}
          {effects.music && (
            <span className="pointer-events-none absolute bottom-2 left-2 z-10 flex items-center gap-1 rounded-full bg-black/60 px-2 py-0.5 text-[10px] text-neutral-200">
              <Music2 size={10} /> {effects.music}
            </span>
          )}
          {dubUrl && <audio ref={dubRef} src={dubUrl} preload="auto" />}
          {(dubBuilding || (effects.dub_lang && dubUrl)) && (
            <span className="pointer-events-none absolute left-2 top-2 z-10 flex items-center gap-1 rounded-full bg-black/60 px-2 py-0.5 text-[10px] text-neutral-200">
              {dubBuilding ? (
                <span className="animate-pulse">
                  building {effects.dub_lang} voice… ~30s first time
                </span>
              ) : (
                <>🗣 {effects.dub_lang} dub</>
              )}
            </span>
          )}
          {translating && (
            <span className="pointer-events-none absolute bottom-2 right-2 z-10 flex items-center gap-1 rounded-full bg-black/60 px-2 py-0.5 text-[10px] text-neutral-200">
              <Languages size={10} className="animate-pulse" /> translating…
            </span>
          )}
          {effects.music && (
            <audio
              ref={musicRef}
              src={`/api/clips/${clip.id}/music-preview?mood=${effects.music}`}
              preload="auto"
              loop
            />
          )}
          {!playing && (
            <button
              onClick={togglePlay}
              title="Play (Space)"
              className="absolute inset-0 z-10 flex items-center justify-center"
            >
              <span className="flex h-11 w-11 items-center justify-center rounded-full bg-black/70 pl-0.5">
                <Play size={20} />
              </span>
            </button>
          )}
        </div>
      </div>

      {/* scrubber: playhead + word-snapping trim handles */}
      <div className="mx-auto w-full max-w-[340px]">
        <div className="flex items-center gap-2">
          <button
            onClick={togglePlay}
            className="rounded-md p-1 text-neutral-300 hover:bg-neutral-800"
            title="Play/pause (Space)"
          >
            {playing ? <Pause size={15} /> : <Play size={15} />}
          </button>
          <div
            ref={trackRef}
            onPointerDown={seekTrack}
            className="relative h-6 flex-1 cursor-pointer"
          >
            <div className="absolute inset-x-0 top-1/2 h-1.5 -translate-y-1/2 rounded-full bg-neutral-800" />
            <div
              className="absolute top-1/2 h-1.5 -translate-y-1/2 rounded-full bg-amber-500/40"
              style={{ left: `${pct(start)}%`, width: `${pct(end) - pct(start)}%` }}
            />
            <div
              className="absolute top-1/2 h-3 w-0.5 -translate-y-1/2 bg-white"
              style={{ left: `${pct(Math.max(dStart, Math.min(now, dEnd)))}%` }}
            />
            <div
              onPointerDown={dragHandle("in")}
              title="Trim start (snaps to words)"
              className="absolute top-1/2 h-5 w-2 -translate-x-1/2 -translate-y-1/2 cursor-ew-resize rounded-sm bg-amber-400"
              style={{ left: `${pct(start)}%` }}
            />
            <div
              onPointerDown={dragHandle("out")}
              title="Trim end (snaps to words)"
              className="absolute top-1/2 h-5 w-2 -translate-x-1/2 -translate-y-1/2 cursor-ew-resize rounded-sm bg-amber-400"
              style={{ left: `${pct(end)}%` }}
            />
          </div>
          <span className="w-14 text-right text-[11px] tabular-nums text-neutral-500">
            {Math.round(end - start)}s
          </span>
        </div>
      </div>

      <p className="text-center text-[11px] leading-relaxed text-neutral-600">
        <kbd>↑</kbd>/<kbd>↓</kbd> select · <kbd>Space</kbd> play · <kbd>A</kbd>{" "}
        approve · <kbd>R</kbd> reject · drag the amber handles to trim
      </p>
      </div>

      <div className="mt-4 space-y-3 xl:sticky xl:top-20 xl:mt-0">
      {/* tabs */}
      <div className="flex gap-1 rounded-lg bg-neutral-900 p-1">
        {TABS.map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`flex-1 rounded-md px-2 py-1.5 text-xs font-medium capitalize transition-colors ${
              tab === t
                ? "bg-neutral-700 text-white"
                : "text-neutral-400 hover:text-neutral-200"
            }`}
          >
            {t}
          </button>
        ))}
      </div>

      {tab === "edit" && (
        <div className="space-y-3">
          <label className="block">
            <span className="text-xs text-neutral-500">Hook</span>
            <div className="mt-1 flex gap-2">
              <input value={hook} onChange={(e) => setHook(e.target.value)} className={input} />
              <button
                onClick={regen}
                disabled={!!busy}
                title="Ask Claude for a fresh hook"
                className="shrink-0 rounded-md border border-neutral-700 px-2.5 transition-colors hover:border-amber-500 hover:text-amber-400 disabled:opacity-50"
              >
                <RefreshCw size={14} className={busy === "regen" ? "animate-spin" : ""} />
              </button>
            </div>
          </label>
          <label className="block">
            <span className="text-xs text-neutral-500">Caption</span>
            <input value={caption} onChange={(e) => setCaption(e.target.value)} className={`${input} mt-1`} />
          </label>
          <div className="flex gap-3">
            <label className="block">
              <span className="text-xs text-neutral-500">
                Start (s){wordTimes.length ? " · snaps" : ""}
              </span>
              <input
                type="number"
                step="0.5"
                value={start}
                onChange={(e) => setStart(Number(e.target.value))}
                onBlur={(e) => setStart(snap(Number(e.target.value)))}
                className={`${input} mt-1 w-24`}
              />
            </label>
            <label className="block">
              <span className="text-xs text-neutral-500">End (s)</span>
              <input
                type="number"
                step="0.5"
                value={end}
                onChange={(e) => setEnd(Number(e.target.value))}
                onBlur={(e) => setEnd(snap(Number(e.target.value)))}
                className={`${input} mt-1 w-24`}
              />
            </label>
          </div>
          {dirty && (
            <button
              onClick={saveEdits}
              disabled={!!busy}
              className="rounded-md bg-neutral-700 px-4 py-2 transition-colors hover:bg-neutral-600 disabled:opacity-50"
            >
              {busy === "save" ? "Saving…" : "Save edits"}
            </button>
          )}
        </div>
      )}

      {tab === "style" && (
        <div className="divide-y divide-neutral-800/50 [&>div]:py-3.5 [&>div:first-child]:pt-0 [&>div:last-child]:pb-0">
          <div>
            <Kicker icon={LayoutTemplate} label="Layout" />
            <div className="mt-1.5 flex gap-1">
              {LAYOUTS.map((l) => (
                <button
                  key={l}
                  onClick={() => setAndSaveLayout(l)}
                  className={`flex-1 ${pill(layout === l)}`}
                >
                  {l}
                </button>
              ))}
            </div>
            {layout === "stack" &&
              clip.render_path &&
              clip.render_settings?.layout_rendered &&
              clip.render_settings.layout_rendered !== "stack" && (
                <p className="mt-1.5 rounded-md border border-amber-800/60 bg-amber-950/40 px-2.5 py-1.5 text-xs text-amber-300">
                  Rendered as <b>{clip.render_settings.layout_rendered}</b> —
                  couldn&apos;t find two people for the stack layout.
                </p>
              )}
          </div>
          <div>
            <Kicker icon={Type} label="Captions" />
            <div className="mt-1.5 grid grid-cols-3 gap-1.5">
              {Object.entries(capPresets).map(([name, cp]) => (
                <button
                  key={name}
                  onClick={() => savePreset({ caption_preset: name })}
                  title={cp.label}
                  className={`flex h-14 flex-col items-center justify-center gap-1 rounded-lg border transition-colors ${
                    capPreset === name
                      ? "border-amber-500 ring-1 ring-amber-500"
                      : "border-neutral-800 hover:border-neutral-600"
                  }`}
                  style={{ background: "#18181b" }}
                >
                  <span
                    className={`px-1 text-[11px] leading-none ${
                      cp.font?.includes("Black") ? "font-black" : "font-medium"
                    } ${cp.back_box ? "rounded-sm px-1.5 py-0.5" : ""}`}
                    style={{
                      color: assColor(cp.fill || cp.keyword_colors?.[0]),
                      background: cp.back_box
                        ? assColor(cp.back_color)
                        : undefined,
                      textShadow: cp.back_box ? undefined : "0 1px 2px #000",
                    }}
                  >
                    {cp.uppercase ? "WORD" : "Word"}
                  </span>
                  <span className="text-[9px] text-neutral-500">{cp.label}</span>
                </button>
              ))}
            </div>
          </div>
          <div>
            <Kicker icon={Palette} label="Color" />
            <div className="mt-1.5 grid grid-cols-4 gap-1.5">
              {Object.entries(colorPresets).map(([name, g]) => (
                <button
                  key={name}
                  onClick={() => savePreset({ color_preset: name })}
                  title={g.label}
                  className={`relative h-14 overflow-hidden rounded-lg border transition-colors ${
                    colorPreset === name
                      ? "border-amber-500 ring-1 ring-amber-500"
                      : "border-neutral-800 hover:border-neutral-600"
                  }`}
                >
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={`/api/clips/${clip.id}/thumbnail`}
                    alt=""
                    className="absolute inset-0 h-full w-full object-cover"
                    style={{ filter: gradeCss(g) }}
                  />
                  <span
                    className="absolute bottom-0.5 left-1 right-1 truncate text-[9px] text-white"
                    style={{ textShadow: "0 1px 3px #000" }}
                  >
                    {g.label}
                  </span>
                </button>
              ))}
            </div>
          </div>
          <div>
            <Kicker icon={Music2} label="Audio" />
            <p className="mt-1.5 text-[10px] font-medium uppercase tracking-wide text-neutral-600">
              Music bed
            </p>
            <div className="mt-1 flex gap-1">
              {MOODS.map((m) => (
                <button
                  key={m}
                  onClick={() => saveEffects({ music: m === "off" ? null : m })}
                  className={`flex-1 ${pill((effects.music || null) === (m === "off" ? null : m))}`}
                >
                  {m}
                </button>
              ))}
            </div>
            {effects.music && (
              <p className="mt-1 text-[10px] leading-relaxed text-neutral-600">
                Ducks automatically under speech · uses your files in
                ~/AutoClip/music/{effects.music}/
              </p>
            )}
            <p className="mt-2.5 text-[10px] font-medium uppercase tracking-wide text-neutral-600">
              Voice polish
            </p>
            <div className="mt-1 grid grid-cols-3 gap-1">
              {Object.entries(audioPresets).map(([name, a]) => (
                <button
                  key={name}
                  onClick={() => {
                    saveEffects({ audio: name });
                    applyPolishPreview(name);
                  }}
                  className={pill(
                    (effects.audio || "clean") === name,
                  )}
                >
                  {a.label}
                </button>
              ))}
            </div>
            <p className="mt-2.5 flex items-center gap-1.5 text-[10px] font-medium uppercase tracking-wide text-neutral-600">
              Voice dub · AI re-voices the clip
              {auditioning && (
                <span className="animate-pulse normal-case text-amber-400">
                  ▶ playing sample…
                </span>
              )}
            </p>
            <div className="mt-1 grid grid-cols-4 gap-1">
              <button
                onClick={() => saveEffects({ dub_lang: null })}
                className={pill(!effects.dub_lang)}
              >
                original
              </button>
              {LANGS.map(([code, name]) => (
                <button
                  key={code}
                  onClick={() => {
                    saveEffects({ dub_lang: code });
                    audition(code, effects.dub_voice || "male",
                      effects.dub_style || "default");
                  }}
                  title={`Neural ${name} voice — click to hear a sample`}
                  className={`uppercase ${pill(effects.dub_lang === code)}`}
                >
                  {code}
                </button>
              ))}
            </div>
            {effects.dub_lang && (
              <div className="mt-1.5 flex gap-1">
                {(["male", "female"] as const).map((g) => (
                  <button
                    key={g}
                    onClick={() => {
                      saveEffects({ dub_voice: g });
                      if (effects.dub_lang)
                        audition(effects.dub_lang, g,
                          effects.dub_style || "default");
                    }}
                    className={`flex-1 ${pill((effects.dub_voice || "male") === g)}`}
                  >
                    {g} voice
                  </button>
                ))}
              </div>
            )}
            {effects.dub_lang && (
              <div className="mt-1.5 grid grid-cols-3 gap-1">
                {Object.entries(voiceStyles).map(([name, vs]) => (
                  <button
                    key={name}
                    onClick={() => {
                      saveEffects({ dub_style: name });
                      audition(effects.dub_lang!, effects.dub_voice || "male", name);
                    }}
                    title="Click to hear this voice character"
                    className={pill((effects.dub_style || "default") === name)}
                  >
                    {vs.label}
                  </button>
                ))}
              </div>
            )}
            {effects.dub_lang && (
              <p className="mt-1 text-[10px] leading-relaxed text-neutral-600">
                Replaces the voice with a neural {effects.dub_lang.toUpperCase()}{" "}
                speaker, timed to the transcript. Pair it with the same
                caption language.
              </p>
            )}
          </div>
          <div>
            <div className="flex items-center justify-between">
              <Kicker icon={Zap} label="Motion" />
              {layout !== "crop" && (
                <span className="text-[10px] text-neutral-600">
                  crop layout only
                </span>
              )}
            </div>
            <div
              className={`mt-1.5 grid grid-cols-3 gap-1 ${
                layout !== "crop" ? "pointer-events-none opacity-40" : ""
              }`}
            >
              {Object.entries(motionPresets).map(([name, m]) => (
                <button
                  key={name}
                  onClick={() => {
                    saveEffects({ motion: name });
                    if (!playing) runMotionDemo();
                  }}
                  title={
                    [
                      m.base_zoom ? "slow push" : "",
                      m.punch ? "punch-ins at audio spikes" : "",
                      m.pulse ? "beat pulse" : "",
                      m.shake ? "handheld shake" : "",
                    ]
                      .filter(Boolean)
                      .join(" + ") || "no motion"
                  }
                  className={pill(
                    (effects.motion || null) === name ||
                      (!effects.motion && name === "slow_push"),
                  )}
                >
                  {m.label}
                </button>
              ))}
            </div>
            <div className="mt-2 flex items-center justify-between gap-3">
              <div>
                <p className="text-xs text-neutral-300">Follow subject</p>
                <p className="text-[10px] text-neutral-600">
                  Crop pans with the SAM 3 tracked subject (crop layout)
                </p>
              </div>
              <Switch
                on={!!effects.subject_follow}
                onChange={(v) => saveEffects({ subject_follow: v })}
              />
            </div>
          </div>
          <div>
            <Kicker icon={Languages} label="Caption language" />
            <div className="mt-1.5 grid grid-cols-4 gap-1">
              <button
                onClick={() => saveEffects({ caption_lang: null })}
                className={pill(!effects.caption_lang)}
              >
                original
              </button>
              {LANGS.map(([code, name]) => (
                <button
                  key={code}
                  onClick={() => saveEffects({ caption_lang: code })}
                  title={`AI-translated ${name} captions`}
                  className={`uppercase ${pill(effects.caption_lang === code)}`}
                >
                  {code}
                </button>
              ))}
            </div>
          </div>
          <div className="rounded-lg border border-neutral-800/80 bg-neutral-900/40 p-2.5">
            <Kicker icon={Zap} label="SAM 3 subject effects" />
            <div className="mt-2 space-y-2">
              {(
                [
                  ["spotlight", "Subject spotlight", "Dim everything but the AI-tracked subject"],
                  ["bg_blur", "Background blur", "Cinematic depth behind the subject"],
                ] as const
              ).map(([k, label, sub]) => (
                <div key={k} className="flex items-center justify-between gap-3">
                  <div>
                    <p className="text-xs text-neutral-300">{label}</p>
                    <p className="text-[10px] text-neutral-600">{sub}</p>
                  </div>
                  <Switch
                    on={!!effects[k]}
                    onChange={(v) => saveEffects({ [k]: v })}
                  />
                </div>
              ))}
              <div className="flex items-center justify-between gap-3">
                <div>
                  <p className="text-xs text-neutral-500">Motion trails</p>
                  <p className="text-[10px] text-neutral-700">
                    Unlocks when your SAM 3 service returns pixel masks
                  </p>
                </div>
                <Switch on={false} disabled />
              </div>
            </div>
          </div>
        </div>
      )}

      {tab === "info" && (
        <div className="space-y-3">
          <div className="flex items-center gap-3">
            <ScoreRing score={clip.score} size={44} />
            <div>
              <span className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${c.chip}`}>
                {c.label}
              </span>
              <p className="mt-1 text-xs text-neutral-500">
                {fmtTime(start)}–{fmtTime(end)} · {Math.round(end - start)}s
                {clip.status !== "candidate" ? ` · ${clip.status}` : ""}
              </p>
            </div>
          </div>
          {breakdown.length > 0 && (
            <div className="space-y-1">
              {breakdown.map(([k, v]) => (
                <div key={k} className="flex items-center gap-2 text-xs">
                  <span className="w-20 shrink-0 capitalize text-neutral-500">
                    {k.replace("_", " ")}
                  </span>
                  <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-neutral-800">
                    <div
                      className={`h-full rounded-full ${c.bar}`}
                      style={{ width: `${(Number(v) / 10) * 100}%` }}
                    />
                  </div>
                  <span className="w-4 text-right text-neutral-400">{v}</span>
                </div>
              ))}
            </div>
          )}
          {clip.reason && (
            <p className="text-xs leading-relaxed text-neutral-400">{clip.reason}</p>
          )}
        </div>
      )}

      {/* decisions: pinned, never inside a tab */}
      <div className="flex flex-wrap gap-2 border-t border-neutral-800 pt-3">
        {renderAllowed ? (
          <button
            onClick={approve}
            disabled={!!busy || rejected}
            className="flex items-center gap-1.5 rounded-md bg-emerald-600 px-4 py-2 font-medium transition-colors hover:bg-emerald-500 disabled:opacity-50"
          >
            <Check size={15} />
            {busy === "approve"
              ? "Queueing…"
              : clip.render_path
                ? "Re-render"
                : "Approve & render"}
          </button>
        ) : (
          <span className="rounded-md border border-red-800/60 bg-red-900/20 px-4 py-2 text-red-300">
            Export disabled
          </span>
        )}
        {clip.render_path && (
          <a
            href={`/api/clips/${clip.id}/file`}
            title="Download MP4"
            className="flex items-center gap-1.5 rounded-md bg-amber-500 px-4 py-2 font-medium text-neutral-950 transition-colors hover:bg-amber-400"
          >
            <Download size={15} />
            Download MP4
          </a>
        )}
        {!rejected && (
          <button
            onClick={reject}
            disabled={!!busy}
            className="flex items-center gap-1.5 rounded-md border border-neutral-700 px-3 py-2 text-neutral-400 transition-colors hover:border-red-700 hover:text-red-400 disabled:opacity-50"
          >
            <X size={15} />
            Reject
          </button>
        )}
        <button
          onClick={() => setConfirmDelete(true)}
          title="Delete clip"
          className="rounded-md px-2 py-2 text-neutral-500 transition-colors hover:bg-red-900/40 hover:text-red-300"
        >
          <Trash2 size={15} />
        </button>
      </div>

      {confirmDelete && (
        <div className="flex items-center gap-3 rounded-lg border border-red-900/60 bg-red-950/40 px-4 py-2.5">
          <span className="text-red-200">Delete this clip?</span>
          <button
            onClick={doDelete}
            disabled={!!busy}
            className="rounded-md bg-red-600 px-3 py-1 text-xs font-medium hover:bg-red-500"
          >
            Delete
          </button>
          <button
            onClick={() => setConfirmDelete(false)}
            className="rounded-md border border-neutral-700 px-3 py-1 text-xs hover:bg-neutral-800"
          >
            Cancel
          </button>
        </div>
      )}

      </div>
    </div>
  );
}
