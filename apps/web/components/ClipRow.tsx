"use client";

import { Clip, fmtTime } from "@/lib/api";

// One clip in the triage queue: everything needed for a keep/kill decision
// in one glance — details and editing live in the ClipDetail panel.
export default function ClipRow({
  clip,
  selected,
  onSelect,
  onApprove,
  onReject,
}: {
  clip: Clip;
  selected: boolean;
  onSelect: () => void;
  onApprove: () => void;
  onReject: () => void;
}) {
  const rejected = clip.status === "rejected";
  const kept = clip.status === "approved" || clip.status === "exported";

  return (
    <div
      data-clip-row
      onClick={onSelect}
      className={`flex cursor-pointer items-center gap-3 rounded-lg border px-3 py-2 transition-colors ${
        selected
          ? "border-amber-500/70 bg-amber-500/5"
          : "border-neutral-800 bg-neutral-900/40 hover:border-neutral-600"
      } ${rejected ? "opacity-40" : ""}`}
    >
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={`/api/clips/${clip.id}/thumbnail`}
        alt=""
        className="h-10 w-[71px] shrink-0 rounded object-cover bg-black"
        onError={(e) => (e.currentTarget.style.visibility = "hidden")}
      />
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm text-neutral-100">
          {clip.hook || clip.title_suggestion || "(no hook)"}
        </p>
        <p className="text-xs text-neutral-500">
          {fmtTime(clip.start_time)} · {Math.round(clip.end_time - clip.start_time)}s
          {kept && !clip.render_path ? " · rendering…" : ""}
        </p>
      </div>
      <span className="shrink-0 text-sm font-semibold text-amber-400">
        {clip.score.toFixed(1)}
      </span>
      <span className="w-4 shrink-0 text-center text-sm">
        {clip.render_path ? "✅" : kept ? "⏳" : rejected ? "✕" : ""}
      </span>
      {!rejected && (
        <span
          className="flex shrink-0 gap-1"
          onClick={(e) => e.stopPropagation()}
        >
          {!kept && (
            <button
              onClick={onApprove}
              title="Approve (A) — renders in background"
              className="rounded-md bg-emerald-900/50 px-2 py-1 text-xs text-emerald-300 transition-colors hover:bg-emerald-700/60"
            >
              ✓
            </button>
          )}
          <button
            onClick={onReject}
            title="Reject (R)"
            className="rounded-md bg-neutral-800 px-2 py-1 text-xs text-neutral-400 transition-colors hover:bg-red-900/50 hover:text-red-300"
          >
            ✕
          </button>
        </span>
      )}
    </div>
  );
}
