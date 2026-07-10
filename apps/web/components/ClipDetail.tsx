"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { api, Clip, fmtTime, Transcript } from "@/lib/api";
import { cat } from "@/lib/categories";
import { useToast } from "@/components/Toast";

type Word = { word: string; start: number; end: number };

// mirrors subtitles.py: 3 words per caption line, karaoke highlight
function captionLines(words: Word[]): Word[][] {
  const lines: Word[][] = [];
  for (let i = 0; i < words.length; i += 3) lines.push(words.slice(i, i + 3));
  return lines;
}

// The selected clip's workbench: a VERTICAL preview (the 9:16 frame that
// actually ships, center-crop approximation) plus the editing controls that
// used to clutter every card. Approve fires the render in the background.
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
  const [playing, setPlaying] = useState(false);
  const [now, setNow] = useState(0); // preview playhead, drives captions
  const [hook, setHook] = useState(clip.hook);
  const [caption, setCaption] = useState(clip.caption);
  const [start, setStart] = useState(clip.start_time);
  const [end, setEnd] = useState(clip.end_time);
  const [busy, setBusy] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [layout, setLayout] = useState(clip.layout || "crop");
  const [capStyle, setCapStyle] = useState(clip.caption_style || "hormozi");
  const toast = useToast();

  const setAndSaveCapStyle = async (cs: typeof capStyle) => {
    setCapStyle(cs);
    try {
      await api.feedback(clip.id, "edited", { caption_style: cs });
      onChanged();
    } catch (e) {
      toast(String(e), "err");
    }
  };

  const setAndSaveLayout = async (l: typeof layout) => {
    setLayout(l);
    try {
      await api.feedback(clip.id, "edited", { layout: l });
      onChanged();
    } catch (e) {
      toast(String(e), "err");
    }
  };

  // switching clips resets local edit state
  useEffect(() => {
    setHook(clip.hook);
    setCaption(clip.caption);
    setStart(clip.start_time);
    setEnd(clip.end_time);
    setConfirmDelete(false);
    setPlaying(false);
    setLayout(clip.layout || "crop");
    setCapStyle(clip.caption_style || "hormozi");
    setNow(clip.start_time);
    const v = videoRef.current;
    if (v) {
      v.pause();
      v.currentTime = clip.start_time;
    }
  }, [clip.id, clip.hook, clip.caption, clip.start_time, clip.end_time]);

  // Space plays/pauses the preview (part of the triage keyboard set)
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

  const dirty =
    hook !== clip.hook ||
    caption !== clip.caption ||
    start !== clip.start_time ||
    end !== clip.end_time;

  const snap = (v: number) => {
    if (!wordTimes.length) return v;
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
    return best;
  };

  // words inside the clip window, grouped like the burned-in subtitles
  const lines = useMemo(() => {
    if (!transcript) return [];
    const words: Word[] = [];
    for (const seg of transcript.segments)
      for (const w of seg.words)
        if (w.start >= start - 0.2 && w.end <= end + 0.2) words.push(w);
    return captionLines(words);
  }, [transcript, start, end]);

  const activeLine = playing || now > start
    ? lines.find((l) => now >= l[0].start - 0.15 && now <= l[l.length - 1].end + 0.15)
    : lines[0]; // before playback: show the first caption as a hint

  // headline layout shows the hook as a persistent panel — the regular
  // 2.5s hook card would double-draw the same text on top of it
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
    // rAF keeps the karaoke word-highlight smooth (timeupdate is ~4Hz)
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

  // decision is instant; rendering happens in the worker queue and the
  // page's polling picks up the download link when it lands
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

  const rejected = clip.status === "rejected";
  const c = cat(clip.clip_type, clip.category_label);
  const breakdown = Object.entries(clip.score_breakdown ?? {});

  return (
    <div className="space-y-3 text-sm">
      <div className="relative mx-auto aspect-[9/16] w-full max-w-[260px] overflow-hidden rounded-xl bg-neutral-950">
        {layout === "blur" && (
          /* eslint-disable-next-line @next/next/no-img-element */
          <img
            src={`/api/clips/${clip.id}/thumbnail`}
            alt=""
            className="absolute inset-0 h-full w-full scale-125 object-cover opacity-60 blur-xl"
          />
        )}
        {layout === "headline" && clip.hook && (
          <div className="absolute left-3 right-3 top-[9%] z-10 text-center text-[19px] font-extrabold uppercase leading-tight text-white">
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
            {/* bottom panel simulation: the second speaker's side of the
                frame; the top half (live video) plays the first speaker */}
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={`/api/clips/${clip.id}/thumbnail`}
              alt=""
              className="h-full w-full object-cover object-right"
            />
          </div>
        )}
        {/* live overlays mirroring the burned-in render: hook card on top,
            karaoke captions at the bottom */}
        {showHookCard && (
          <div className="pointer-events-none absolute left-3 right-3 top-[10%] text-center">
            <span className="box-decoration-clone bg-black px-2 py-0.5 text-[15px] font-extrabold uppercase leading-snug text-white">
              {clip.hook}
            </span>
          </div>
        )}
        {activeLine && (
          <div
            className={`pointer-events-none absolute left-2 right-2 text-center leading-tight ${
              capStyle === "hormozi"
                ? "bottom-[18%] text-[19px] font-black uppercase"
                : capStyle === "minimal"
                  ? "bottom-[18%] text-[13px] font-semibold"
                  : "bottom-[18%] text-[17px] font-extrabold"
            }`}
            style={{
              textShadow:
                "-2px -2px 0 #000, 2px -2px 0 #000, -2px 2px 0 #000, 2px 2px 0 #000, 0 3px 4px #000",
            }}
          >
            {(capStyle === "hormozi"
              ? activeLine.slice(0, 2)
              : activeLine
            ).map((w, i, arr) => {
              const keyword =
                i ===
                arr.reduce(
                  (best, x, xi) =>
                    x.word.length > arr[best].word.length ? xi : best,
                  0,
                );
              const lit =
                capStyle === "karaoke"
                  ? now >= w.start && playing
                  : keyword;
              return (
                <span
                  key={i}
                  className={lit ? "text-amber-300" : "text-white"}
                >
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
            className="absolute inset-0 flex items-center justify-center"
          >
            <span className="flex h-12 w-12 items-center justify-center rounded-full bg-black/70 pl-1 text-xl">
              ▶
            </span>
          </button>
        )}
        <span className="absolute left-2 top-2 z-10 rounded bg-black/70 px-1.5 py-0.5 text-[10px] text-neutral-300">
          9:16 · {layout} preview
        </span>
      </div>

      <div className="mx-auto flex w-full max-w-[260px] gap-1">
        {(["hormozi", "karaoke", "minimal"] as const).map((cs) => (
          <button
            key={cs}
            onClick={() => setAndSaveCapStyle(cs)}
            title={
              {
                hormozi:
                  "Word-by-word bold uppercase with a highlighted keyword — the pro standard",
                karaoke: "3-word lines, active word fills as spoken",
                minimal:
                  "Dynamic minimalism: calm mixed-case with keyword emphasis",
              }[cs]
            }
            className={`flex-1 rounded-md border px-1 py-1 text-[11px] transition-colors ${
              capStyle === cs
                ? "border-amber-500 bg-amber-500/10 text-amber-300"
                : "border-neutral-800 text-neutral-400 hover:border-neutral-600"
            }`}
          >
            {cs}
          </button>
        ))}
      </div>

      {clip.render_path &&
        clip.render_settings?.layout_rendered &&
        clip.render_settings.layout_rendered !== clip.layout && (
          <p className="mx-auto w-full max-w-[260px] rounded-md border border-amber-800/60 bg-amber-950/40 px-2.5 py-1.5 text-xs text-amber-300">
            Rendered as <b>{clip.render_settings.layout_rendered}</b> —
            couldn&apos;t find two people for the stack layout. Re-render to
            try again.
          </p>
        )}
      <div className="mx-auto flex w-full max-w-[260px] gap-1">
        {(["crop", "blur", "headline", "stack"] as const).map((l) => (
          <button
            key={l}
            onClick={() => setAndSaveLayout(l)}
            title={
              {
                crop: "Full-bleed, subject-tracked crop",
                blur: "Full frame with blurred fill — nothing lost",
                headline: "Big persistent title card above the full frame",
                stack: "Two speakers stacked (needs 2 people)",
              }[l]
            }
            className={`flex-1 rounded-md border px-1 py-1 text-[11px] transition-colors ${
              layout === l
                ? "border-amber-500 bg-amber-500/10 text-amber-300"
                : "border-neutral-800 text-neutral-400 hover:border-neutral-600"
            }`}
          >
            {l}
          </button>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <span className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${c.chip}`}>
          {c.label}
        </span>
        <span className="font-semibold text-amber-400">{clip.score.toFixed(1)}</span>
        <span className="text-neutral-400">
          {fmtTime(start)}–{fmtTime(end)} · {Math.round(end - start)}s
        </span>
        {clip.status !== "candidate" && (
          <span className="text-xs font-medium uppercase tracking-wide text-neutral-500">
            {clip.status}
          </span>
        )}
      </div>

      {clip.reason && <p className="text-xs text-neutral-500">{clip.reason}</p>}

      <label className="block">
        <span className="text-xs text-neutral-500">Hook</span>
        <div className="mt-1 flex gap-2">
          <input
            value={hook}
            onChange={(e) => setHook(e.target.value)}
            className="w-full rounded-md border border-neutral-700 bg-neutral-900 px-3 py-2 outline-none transition-colors focus:border-amber-500"
          />
          <button
            onClick={regen}
            disabled={!!busy}
            title="Ask Claude for a fresh hook"
            className="shrink-0 rounded-md border border-neutral-700 px-3 py-2 transition-colors hover:border-amber-500 hover:text-amber-400 disabled:opacity-50"
          >
            {busy === "regen" ? "…" : "↻"}
          </button>
        </div>
      </label>
      <label className="block">
        <span className="text-xs text-neutral-500">Caption</span>
        <input
          value={caption}
          onChange={(e) => setCaption(e.target.value)}
          className="mt-1 w-full rounded-md border border-neutral-700 bg-neutral-900 px-3 py-2 outline-none transition-colors focus:border-amber-500"
        />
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
            className="mt-1 w-24 rounded-md border border-neutral-700 bg-neutral-900 px-3 py-2 outline-none focus:border-amber-500"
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
            className="mt-1 w-24 rounded-md border border-neutral-700 bg-neutral-900 px-3 py-2 outline-none focus:border-amber-500"
          />
        </label>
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

      <div className="flex flex-wrap gap-2 pt-1">
        {dirty && (
          <button
            onClick={saveEdits}
            disabled={!!busy}
            className="rounded-md bg-neutral-700 px-4 py-2 transition-colors hover:bg-neutral-600 disabled:opacity-50"
          >
            {busy === "save" ? "Saving…" : "Save edits"}
          </button>
        )}
        {renderAllowed ? (
          <button
            onClick={approve}
            disabled={!!busy || rejected}
            className="rounded-md bg-emerald-600 px-4 py-2 font-medium transition-colors hover:bg-emerald-500 disabled:opacity-50"
          >
            {busy === "approve"
              ? "Queueing…"
              : clip.render_path
                ? "Re-render"
                : "Approve & render"}
          </button>
        ) : (
          <span className="rounded-md border border-red-800/60 bg-red-900/20 px-4 py-2 text-red-300">
            Analysis-only — export disabled
          </span>
        )}
        {clip.render_path && (
          <a
            href={`/api/clips/${clip.id}/file`}
            className="rounded-md bg-amber-500 px-4 py-2 font-medium text-neutral-950 transition-colors hover:bg-amber-400"
          >
            ⬇ Download MP4
          </a>
        )}
        {!rejected && (
          <button
            onClick={reject}
            disabled={!!busy}
            className="rounded-md border border-neutral-700 px-4 py-2 text-neutral-400 transition-colors hover:border-red-700 hover:text-red-400 disabled:opacity-50"
          >
            Reject
          </button>
        )}
        <button
          onClick={() => setConfirmDelete(true)}
          title="Delete clip"
          className="rounded-md px-2 py-2 text-neutral-500 transition-colors hover:bg-red-900/40 hover:text-red-300"
        >
          🗑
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

      <p className="pt-1 text-[11px] leading-relaxed text-neutral-600">
        Keyboard: <kbd>↑</kbd>/<kbd>↓</kbd> select · <kbd>Space</kbd> play ·{" "}
        <kbd>A</kbd> approve · <kbd>R</kbd> reject
      </p>
    </div>
  );
}
