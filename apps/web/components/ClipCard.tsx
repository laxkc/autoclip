"use client";

import { useRef, useState } from "react";
import { api, Clip, fmtTime } from "@/lib/api";
import { cat } from "@/lib/categories";
import { useToast } from "@/components/Toast";

// Review card: thumbnail poster that swaps to the SOURCE video seeked to
// the clip range on play (no render needed), editable hook/caption/trim,
// approve -> render -> download, reject, delete.
export default function ClipCard({
  clip,
  renderAllowed,
  onChanged,
  wordTimes = [],
}: {
  clip: Clip;
  renderAllowed: boolean;
  onChanged: () => void;
  wordTimes?: number[];
}) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [playing, setPlaying] = useState(false);
  const [showVideo, setShowVideo] = useState(false);
  const [hook, setHook] = useState(clip.hook);
  const [caption, setCaption] = useState(clip.caption);
  const [start, setStart] = useState(clip.start_time);
  const [end, setEnd] = useState(clip.end_time);
  const [busy, setBusy] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const toast = useToast();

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

  const preview = () => {
    setShowVideo(true);
    const v = videoRef.current;
    if (!v) return;
    if (playing) {
      v.pause();
      setPlaying(false);
      return;
    }
    v.currentTime = start;
    v.play();
    setPlaying(true);
    const onTime = () => {
      if (v.currentTime >= end) {
        v.pause();
        setPlaying(false);
        v.removeEventListener("timeupdate", onTime);
      }
    };
    v.addEventListener("timeupdate", onTime);
  };

  const act = async (
    fn: () => Promise<unknown>,
    label: string,
    okMsg?: string,
  ) => {
    setBusy(label);
    try {
      await fn();
      if (okMsg) toast(okMsg);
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

  const approveAndRender = () =>
    act(
      async () => {
        if (dirty)
          await api.feedback(clip.id, "edited", {
            hook,
            caption,
            start_time: start,
            end_time: end,
          });
        const { job_id } = await api.render(clip.id);
        for (;;) {
          const job = await api.job(job_id);
          if (job.status === "done") return;
          if (job.status === "failed") throw new Error(job.error);
          await new Promise((r) => setTimeout(r, 2000));
        }
      },
      "render",
      "Clip rendered — ready to download",
    );

  const reject = () =>
    act(() => api.feedback(clip.id, "rejected"), "reject", "Clip rejected");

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
    <div
      className={`grid gap-5 rounded-xl border border-neutral-800 bg-neutral-900/40 p-5 md:grid-cols-[240px_1fr] ${
        rejected ? "opacity-50" : ""
      }`}
    >
      <div>
        <div className="relative aspect-video overflow-hidden rounded-lg bg-black">
          {showVideo ? (
            <video
              ref={videoRef}
              src={`/api/videos/${clip.video_id}/file`}
              preload="metadata"
              className="h-full w-full"
              onLoadedMetadata={(e) => {
                e.currentTarget.currentTime = start;
              }}
            />
          ) : (
            <>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={`/api/clips/${clip.id}/thumbnail`}
                alt=""
                className="h-full w-full object-cover"
                onError={(e) => (e.currentTarget.style.display = "none")}
              />
              <button
                onClick={preview}
                className="absolute inset-0 flex items-center justify-center bg-black/30 transition-colors hover:bg-black/10"
              >
                <span className="flex h-12 w-12 items-center justify-center rounded-full bg-black/70 pl-1 text-xl">
                  ▶
                </span>
              </button>
            </>
          )}
        </div>
        {showVideo && (
          <button
            onClick={preview}
            className="mt-2 w-full rounded-md bg-neutral-800 py-1.5 text-sm transition-colors hover:bg-neutral-700"
          >
            {playing ? "⏸ Pause" : "▶ Play clip"}
          </button>
        )}
        {breakdown.length > 0 && (
          <div className="mt-3 space-y-1.5">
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
      </div>

      <div className="space-y-3 text-sm">
        <div className="flex flex-wrap items-center gap-2.5">
          <span
            className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${c.chip}`}
          >
            {c.label}
          </span>
          <span className="text-base font-semibold text-amber-400">
            {clip.score.toFixed(1)}
          </span>
          <span className="text-neutral-400">
            {fmtTime(start)}–{fmtTime(end)} · {Math.round(end - start)}s
          </span>
          {clip.status !== "candidate" && (
            <span className="text-xs font-medium uppercase tracking-wide text-neutral-500">
              {clip.status}
            </span>
          )}
          <button
            onClick={() => setConfirmDelete(true)}
            title="Delete clip"
            className="ml-auto rounded-md px-2 py-1 text-neutral-500 transition-colors hover:bg-red-900/40 hover:text-red-300"
          >
            ✕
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

        {clip.reason && <p className="text-neutral-400">{clip.reason}</p>}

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
              Start (s){wordTimes.length ? " · snaps to words" : ""}
            </span>
            <input
              type="number"
              step="0.5"
              value={start}
              onChange={(e) => setStart(Number(e.target.value))}
              onBlur={(e) => setStart(snap(Number(e.target.value)))}
              className="mt-1 w-28 rounded-md border border-neutral-700 bg-neutral-900 px-3 py-2 outline-none focus:border-amber-500"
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
              className="mt-1 w-28 rounded-md border border-neutral-700 bg-neutral-900 px-3 py-2 outline-none focus:border-amber-500"
            />
          </label>
        </div>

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
              onClick={approveAndRender}
              disabled={!!busy || rejected}
              className="rounded-md bg-emerald-600 px-4 py-2 font-medium transition-colors hover:bg-emerald-500 disabled:opacity-50"
            >
              {busy === "render"
                ? "Rendering…"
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
              {busy === "reject" ? "…" : "Reject"}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
