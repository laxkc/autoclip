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
      .exports()
      .then(setClips)
      .catch((e) => setError(String(e)));
  }, []);

  const categories = useMemo(() => {
    if (!clips) return [];
    const counts = new Map<string, number>();
    for (const c of clips)
      counts.set(c.clip_type, (counts.get(c.clip_type) ?? 0) + 1);
    return [...counts.entries()].sort((a, b) => b[1] - a[1]);
  }, [clips]);

  const shown =
    clips?.filter((c) => filter === "all" || c.clip_type === filter) ?? [];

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
          <h1 className="text-2xl font-semibold">Exports</h1>
          <p className="mt-1 text-sm text-neutral-500">
            Every rendered clip, organized by category — each category is its
            own content line.
          </p>
        </div>
        {shown.length > 0 && (
          <a
            href={`/api/exports/zip${filter === "all" ? "" : `?category=${filter}`}`}
            className="rounded-md bg-amber-500 px-4 py-2 text-sm font-medium text-neutral-950 hover:bg-amber-400"
          >
            ⬇ Download {filter === "all" ? "all" : cat(filter).label} (
            {shown.length})
          </a>
        )}
      </div>

      {clips.length === 0 ? (
        <div className="rounded-xl border border-dashed border-neutral-700 p-16 text-center text-neutral-400">
          Nothing exported yet — approve clips on a video page and they&apos;ll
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
            {categories.map(([type, n]) => (
              <button
                key={type}
                onClick={() => setFilter(type)}
                className={`rounded-full border px-3 py-1 text-sm transition-colors ${
                  filter === type
                    ? cat(type).chip + " brightness-125"
                    : "border-neutral-700 text-neutral-300 hover:border-neutral-500"
                }`}
              >
                {cat(type).label} ({n})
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
                    className={`absolute left-2 top-2 rounded-full border px-2 py-0.5 text-xs font-medium ${cat(c.clip_type).chip}`}
                  >
                    {cat(c.clip_type).label}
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
                  <a
                    href={`/api/clips/${c.id}/file`}
                    className="inline-block rounded-md bg-neutral-800 px-3 py-1.5 text-sm transition-colors hover:bg-neutral-700"
                  >
                    ⬇ Download MP4
                  </a>
                </div>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
