"use client";

import { Check, CircleCheck, Loader2, X } from "lucide-react";
import { Clip, fmtTime } from "@/lib/api";
import ScoreRing from "@/components/ScoreRing";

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
      <ScoreRing score={clip.score} size={30} />
      <span className="w-5 shrink-0 text-center">
        {clip.render_path ? (
          <CircleCheck size={16} className="inline text-emerald-400" />
        ) : kept ? (
          <Loader2 size={15} className="inline animate-spin text-amber-400" />
        ) : rejected ? (
          <X size={15} className="inline text-neutral-600" />
        ) : null}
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
              <Check size={13} />
            </button>
          )}
          <button
            onClick={onReject}
            title="Reject (R)"
            className="rounded-md bg-neutral-800 px-2 py-1 text-xs text-neutral-400 transition-colors hover:bg-red-900/50 hover:text-red-300"
          >
            <X size={13} />
          </button>
        </span>
      )}
    </div>
  );
}
