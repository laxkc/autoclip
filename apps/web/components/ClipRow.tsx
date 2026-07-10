"use client";

import { Check, CircleCheck, Loader2, X } from "lucide-react";
import { Clip, fmtTime } from "@/lib/api";
import ScoreRing from "@/components/ScoreRing";

// One clip in the editor's left strip (docs/12): thumbnail-first compact
// item — keep/kill in one glance, editing lives in the workspace.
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
      className={`group flex cursor-pointer items-center gap-2 rounded-lg border p-1.5 transition-colors ${
        selected
          ? "border-amber-500/70 bg-amber-500/5"
          : "border-transparent hover:border-neutral-700 hover:bg-neutral-900/60"
      } ${rejected ? "opacity-40" : ""}`}
    >
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={`/api/clips/${clip.id}/thumbnail`}
        alt=""
        loading="lazy"
        className="h-12 w-9 shrink-0 rounded-md bg-black object-cover"
        onError={(e) => (e.currentTarget.style.visibility = "hidden")}
      />
      <div className="min-w-0 flex-1">
        <p className="line-clamp-2 text-[11px] leading-tight text-neutral-200">
          {clip.hook || clip.title_suggestion || "(no hook)"}
        </p>
        <p className="mt-0.5 flex items-center gap-1.5 text-[10px] text-neutral-500">
          {fmtTime(clip.start_time)} ·{" "}
          {Math.round(clip.end_time - clip.start_time)}s
          {clip.render_path ? (
            <CircleCheck size={11} className="text-emerald-400" />
          ) : kept ? (
            <Loader2 size={11} className="animate-spin text-amber-400" />
          ) : null}
        </p>
      </div>
      <ScoreRing score={clip.score} size={24} />
      {!rejected && (
        <span
          className="flex shrink-0 flex-col gap-0.5 opacity-0 transition-opacity group-hover:opacity-100"
          onClick={(e) => e.stopPropagation()}
        >
          {!kept && (
            <button
              onClick={onApprove}
              title="Approve (A) — renders in background"
              className="rounded p-0.5 text-emerald-400 transition-colors hover:bg-emerald-500/15"
            >
              <Check size={13} />
            </button>
          )}
          <button
            onClick={onReject}
            title="Reject (R)"
            className="rounded p-0.5 text-neutral-400 transition-colors hover:bg-red-500/15 hover:text-red-400"
          >
            <X size={13} />
          </button>
        </span>
      )}
    </div>
  );
}
