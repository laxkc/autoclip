"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  Check,
  Download,
  Pause,
  Play,
  RefreshCw,
  Trash2,
  X,
} from "lucide-react";
import { api, Clip, fmtTime, Transcript } from "@/lib/api";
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
  }, [clip.id, clip.hook, clip.caption, clip.start_time, clip.end_time]);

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
    if (playing) {
      v.pause();
      setPlaying(false);
      return;
    }
    if (v.currentTime < start || v.currentTime >= end) v.currentTime = start;
    v.play();
    setPlaying(true);
    const tick = () => {
      setNow(v.currentTime);
      if (v.currentTime >= end) {
        v.pause();
        setPlaying(false);
        return;
      }
      if (!v.paused) requestAnimationFrame(tick);
      else setPlaying(false);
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
    <div className="space-y-3 text-sm">
      {/* device-frame canvas: the 9:16 boundary is always visible */}
      <div className="mx-auto w-full max-w-[250px] rounded-[2rem] border-4 border-neutral-800 bg-neutral-800 shadow-xl shadow-black/40">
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
            className={
              layout === "crop"
                ? "h-full w-full object-cover"
                : layout === "headline"
                  ? "relative top-[30%] h-auto w-full object-contain"
                  : layout === "stack"
                    ? "h-1/2 w-full object-cover object-left"
                    : "relative top-1/2 h-auto w-full -translate-y-1/2 object-contain"
            }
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
              {activeLine.map((w, i, arr) => {
                const keyword =
                  i ===
                  arr.reduce(
                    (best, x, xi) =>
                      x.word.length > arr[best].word.length ? xi : best,
                    0,
                  );
                const lit =
                  capStyle === "karaoke" ? now >= w.start && playing : keyword;
                return (
                  <span key={i} className={lit ? "text-amber-300" : "text-white"}>
                    {w.word}{" "}
                  </span>
                );
              })}
            </div>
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
      <div className="mx-auto w-full max-w-[250px]">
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
        <div className="space-y-3">
          <div>
            <span className="text-xs font-medium uppercase tracking-wide text-neutral-500">
              Layout
            </span>
            <div className="mt-1.5 flex gap-1">
              {LAYOUTS.map((l) => (
                <button
                  key={l}
                  onClick={() => setAndSaveLayout(l)}
                  title={
                    {
                      crop: "Full-bleed, subject-tracked crop",
                      blur: "Full frame with blurred fill — nothing lost",
                      headline: "Persistent title card above the full frame",
                      stack: "Two speakers stacked (needs 2 people)",
                    }[l]
                  }
                  className={`flex-1 rounded-md border px-1 py-1.5 text-[11px] transition-colors ${
                    layout === l
                      ? "border-amber-500 bg-amber-500/10 text-amber-300"
                      : "border-neutral-800 text-neutral-400 hover:border-neutral-600"
                  }`}
                >
                  {l}
                </button>
              ))}
            </div>
          </div>
          <div>
            <span className="text-xs font-medium uppercase tracking-wide text-neutral-500">
              Captions
            </span>
            <div className="mt-1.5 flex gap-1">
              {CAP_STYLES.map((cs) => (
                <button
                  key={cs}
                  onClick={() => setAndSaveCapStyle(cs)}
                  title={
                    {
                      hormozi: "Word-by-word bold uppercase, highlighted keyword — the pro standard",
                      karaoke: "3-word lines, active word fills as spoken",
                      minimal: "Calm mixed-case with keyword emphasis",
                    }[cs]
                  }
                  className={`flex-1 rounded-md border px-1 py-1.5 text-[11px] transition-colors ${
                    capStyle === cs
                      ? "border-amber-500 bg-amber-500/10 text-amber-300"
                      : "border-neutral-800 text-neutral-400 hover:border-neutral-600"
                  }`}
                >
                  {cs}
                </button>
              ))}
            </div>
          </div>
          <div>
            <span className="text-xs font-medium uppercase tracking-wide text-neutral-500">
              Effects
            </span>
            <div className="mt-1.5 space-y-2">
              <label className="flex items-center justify-between text-xs text-neutral-300">
                Music bed
                <select
                  value={effects.music || "off"}
                  onChange={(e) => saveEffects({ music: e.target.value })}
                  className="rounded-md border border-neutral-700 bg-neutral-900 px-2 py-1 text-xs"
                >
                  {["off", "chill", "upbeat", "tense", "emotional"].map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex items-center justify-between text-xs text-neutral-300">
                Punch zooms at audio spikes
                <input
                  type="checkbox"
                  checked={!!effects.punch_zoom}
                  onChange={(e) => saveEffects({ punch_zoom: e.target.checked })}
                />
              </label>
              <label className="flex items-center justify-between text-xs text-neutral-300">
                Caption language
                <select
                  value={effects.caption_lang || ""}
                  onChange={(e) =>
                    saveEffects({ caption_lang: e.target.value || null })
                  }
                  className="rounded-md border border-neutral-700 bg-neutral-900 px-2 py-1 text-xs"
                >
                  <option value="">original</option>
                  {["es", "fr", "de", "pt", "hi", "ja"].map((l) => (
                    <option key={l} value={l}>
                      {l}
                    </option>
                  ))}
                </select>
              </label>
              {(["spotlight", "bg_blur", "trails"] as const).map((k) => (
                <label
                  key={k}
                  title="Needs mask support on your SAM3 GPU service (spec in docs/10)"
                  className="flex items-center justify-between text-xs text-neutral-600"
                >
                  {k === "spotlight"
                    ? "Subject spotlight"
                    : k === "bg_blur"
                      ? "Background blur"
                      : "Motion trails"}{" "}
                  · needs GPU masks
                  <input type="checkbox" disabled checked={false} />
                </label>
              ))}
              <p className="text-[10px] leading-relaxed text-neutral-600">
                Music: drop royalty-free files in ~/AutoClip/music/&lt;mood&gt;/
              </p>
            </div>
          </div>
          {clip.render_path &&
            clip.render_settings?.layout_rendered &&
            clip.render_settings.layout_rendered !== clip.layout && (
              <p className="rounded-md border border-amber-800/60 bg-amber-950/40 px-2.5 py-1.5 text-xs text-amber-300">
                Rendered as <b>{clip.render_settings.layout_rendered}</b> —
                couldn&apos;t find two people for the stack layout.
              </p>
            )}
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

      <p className="text-[11px] leading-relaxed text-neutral-600">
        <kbd>↑</kbd>/<kbd>↓</kbd> select · <kbd>Space</kbd> play · <kbd>A</kbd>{" "}
        approve · <kbd>R</kbd> reject · drag the amber handles to trim
      </p>
    </div>
  );
}
