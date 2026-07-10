"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { api, ExportClip, fmtTime } from "@/lib/api";
import { cat } from "@/lib/categories";

export default function ExportsPage() {
  const [clips, setClips] = useState<ExportClip[] | null>(null);
  const [filter, setFilter] = useState<string>("all");
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .lines()
      .then(setClips)
      .catch((e) => setError(String(e)));
  }, []);

  const labelOf = (c: ExportClip) =>
    cat(c.clip_type, c.category_label).label;

  const categories = useMemo(() => {
    if (!clips) return [];
    const counts = new Map<string, { n: number; slug: string }>();
    for (const c of clips) {
      const l = labelOf(c);
      const e = counts.get(l) ?? { n: 0, slug: c.clip_type };
      e.n += 1;
      counts.set(l, e);
    }
    return [...counts.entries()].sort((a, b) => b[1].n - a[1].n);
  }, [clips]);

  const shown =
    clips?.filter((c) => filter === "all" || labelOf(c) === filter) ?? [];

  if (error) return <p className="text-red-400">{error}</p>;
  if (!clips)
    return (
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {[...Array(6)].map((_, i) => (
          <div key={i} className="h-64 animate-pulse rounded-xl bg-neutral-900" />
        ))}
      </div>
    );

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Content Lines</h1>
          <p className="mt-1 text-sm text-neutral-500">
            Clips from every video accumulate into shared content lines —
            each line is a repeatable posting format.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <a
            href="/api/posting-plan?format=csv"
            className="rounded-md border border-neutral-600 px-4 py-2 text-sm text-neutral-200 hover:border-amber-500 hover:text-amber-300"
            title="3-week batch schedule: daily pillar rotation, weekly compilation anchors"
          >
            📅 Posting plan (CSV)
          </a>
          <a
            href="/api/posting-plan"
            target="_blank"
            className="rounded-md border border-neutral-700 px-3 py-2 text-sm text-neutral-400 hover:border-neutral-500"
          >
            JSON
          </a>
        </div>
        {shown.some((c) => c.render_path) && (
          <a
            href={`/api/exports/zip${filter === "all" ? "" : `?label=${encodeURIComponent(filter)}`}`}
            className="rounded-md bg-amber-500 px-4 py-2 text-sm font-medium text-neutral-950 hover:bg-amber-400"
          >
            ⬇ Download rendered {filter === "all" ? "" : filter} (
            {shown.filter((c) => c.render_path).length})
          </a>
        )}
      </div>

      {clips.length === 0 ? (
        <div className="rounded-xl border border-dashed border-neutral-700 p-16 text-center text-neutral-400">
          No clips yet — process a video and its content lines will
          collect here.
        </div>
      ) : (
        <>
          <div className="mb-6 flex flex-wrap gap-2">
            <button
              onClick={() => setFilter("all")}
              className={`rounded-full border px-3 py-1 text-sm transition-colors ${
                filter === "all"
                  ? "border-neutral-200 bg-neutral-100 text-neutral-950"
                  : "border-neutral-700 text-neutral-300 hover:border-neutral-500"
              }`}
            >
              All ({clips.length})
            </button>
            {categories.map(([label, info]) => (
              <button
                key={label}
                onClick={() => setFilter(label)}
                className={`rounded-full border px-3 py-1 text-sm transition-colors ${
                  filter === label
                    ? cat(info.slug, label).chip + " brightness-125"
                    : "border-neutral-700 text-neutral-300 hover:border-neutral-500"
                }`}
              >
                {label} ({info.n})
              </button>
            ))}
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {shown.map((c) => (
              <div
                key={c.id}
                className="overflow-hidden rounded-xl border border-neutral-800 bg-neutral-900/40"
              >
                <div className="relative aspect-video bg-black">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={`/api/clips/${c.id}/thumbnail`}
                    alt=""
                    className="h-full w-full object-cover"
                    onError={(e) => (e.currentTarget.style.display = "none")}
                  />
                  <span
                    className={`absolute left-2 top-2 rounded-full border px-2 py-0.5 text-xs font-medium ${cat(c.clip_type, c.category_label).chip}`}
                  >
                    {cat(c.clip_type, c.category_label).label}
                  </span>
                  <span className="absolute bottom-2 right-2 rounded bg-black/80 px-1.5 py-0.5 text-xs">
                    {Math.round(c.end_time - c.start_time)}s
                  </span>
                </div>
                <div className="p-4">
                  <p className="mb-1 line-clamp-2 text-sm font-medium">
                    {c.hook || c.title_suggestion || "Untitled clip"}
                  </p>
                  <p className="mb-3 text-xs text-neutral-500">
                    <Link
                      href={`/videos/${c.video_id}`}
                      className="hover:text-neutral-300"
                    >
                      {c.video_title}
                    </Link>{" "}
                    · {fmtTime(c.start_time)} · ★ {c.score.toFixed(1)}
                  </p>
                  {c.render_path ? (
                    <a
                      href={`/api/clips/${c.id}/file`}
                      className="inline-block rounded-md bg-neutral-800 px-3 py-1.5 text-sm transition-colors hover:bg-neutral-700"
                    >
                      ⬇ Download MP4
                    </a>
                  ) : (
                    <Link
                      href={`/videos/${c.video_id}`}
                      className="inline-block rounded-md border border-neutral-700 px-3 py-1.5 text-sm text-neutral-400 transition-colors hover:border-neutral-500"
                    >
                      Review & render →
                    </Link>
                  )}
                </div>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
