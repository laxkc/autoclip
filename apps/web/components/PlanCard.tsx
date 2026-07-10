"use client";

import { useState } from "react";
import { api, ContentPlan } from "@/lib/api";
import { cat } from "@/lib/categories";
import { useToast } from "@/components/Toast";

// A content line's ready-made plan (docs/09 7b): compilation or series,
// with AI-ordered beats. Render on demand, then download the result(s).
export default function PlanCard({
  plan,
  renderAllowed,
  onChanged,
}: {
  plan: ContentPlan;
  renderAllowed: boolean;
  onChanged: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const c = cat(plan.category_slug, plan.category_label);

  const move = async (i: number, dir: number) => {
    const j2 = i + dir;
    if (j2 < 0 || j2 >= plan.segments.length) return;
    const segs = [...plan.segments];
    [segs[i], segs[j2]] = [segs[j2], segs[i]];
    try {
      await api.patchPlan(plan.id, segs);
      onChanged();
    } catch (e) {
      toast(String(e), "err");
    }
  };

  const render = async () => {
    setBusy(true);
    try {
      const { job_id } = await api.renderPlan(plan.id);
      for (;;) {
        const job = await api.job(job_id);
        if (job.status === "done") break;
        if (job.status === "failed") throw new Error(job.error);
        await new Promise((r) => setTimeout(r, 2500));
      }
      toast(
        plan.kind === "compilation"
          ? "Compilation rendered"
          : "Series parts rendered",
      );
      onChanged();
    } catch (e) {
      toast(String(e), "err");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mb-4 rounded-xl border border-dashed border-neutral-600 bg-neutral-900/60 p-4">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="text-lg">
          {plan.kind === "compilation" ? "📦" : "📺"}
        </span>
        <span className="font-medium text-neutral-100">
          {plan.kind === "compilation" ? "Compilation" : "Series"}:{" "}
          {plan.title || c.label}
        </span>
        <span className="text-neutral-500">
          {plan.segments.length} beats
        </span>
      </div>
      <p className="mt-1 text-sm text-amber-300">“{plan.hook}”</p>
      {plan.reasoning && (
        <p className="mt-1 text-xs text-neutral-500">{plan.reasoning}</p>
      )}
      <ol className="mt-2 space-y-0.5 text-xs text-neutral-400">
        {plan.segments.map((s, i) => (
          <li key={i} className="flex items-center gap-1.5">
            <span className="flex gap-0.5">
              <button
                onClick={() => move(i, -1)}
                disabled={busy || i === 0}
                title="Move beat up"
                className="rounded px-1 text-neutral-500 hover:bg-neutral-800 hover:text-neutral-200 disabled:opacity-30"
              >
                ↑
              </button>
              <button
                onClick={() => move(i, 1)}
                disabled={busy || i === plan.segments.length - 1}
                title="Move beat down"
                className="rounded px-1 text-neutral-500 hover:bg-neutral-800 hover:text-neutral-200 disabled:opacity-30"
              >
                ↓
              </button>
            </span>
            {i + 1}. {Math.round(s.end - s.start)}s — {s.beat_note || "beat"}
          </li>
        ))}
      </ol>
      <div className="mt-3 flex flex-wrap gap-2">
        {renderAllowed ? (
          <button
            onClick={render}
            disabled={busy}
            className="rounded-md bg-emerald-600 px-4 py-2 text-sm font-medium transition-colors hover:bg-emerald-500 disabled:opacity-50"
          >
            {busy
              ? "Rendering…"
              : plan.render_paths.length
                ? "Re-render"
                : plan.kind === "compilation"
                  ? "Render compilation"
                  : "Render series"}
          </button>
        ) : (
          <span className="rounded-md border border-red-800/60 bg-red-900/20 px-4 py-2 text-sm text-red-300">
            Analysis-only — export disabled
          </span>
        )}
        {plan.render_paths.map((_, i) => (
          <a
            key={i}
            href={`/api/plans/${plan.id}/file?part=${i}`}
            className="rounded-md bg-amber-500 px-4 py-2 text-sm font-medium text-neutral-950 transition-colors hover:bg-amber-400"
          >
            ⬇{" "}
            {plan.kind === "series"
              ? `Part ${i + 1}`
              : "Download compilation"}
          </a>
        ))}
      </div>
    </div>
  );
}
