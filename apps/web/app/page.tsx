"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { api, fmtTime, Video } from "@/lib/api";
import RightsBadge from "@/components/RightsBadge";
import { useToast } from "@/components/Toast";

function StatusChip({ v }: { v: Video }) {
  const job = v.latest_job;
  if (!job)
    return <span className="text-xs text-neutral-500">no job</span>;
  if (job.status === "failed")
    return (
      <span className="rounded-full bg-red-900/50 px-2 py-0.5 text-xs text-red-300">
        failed
      </span>
    );
  if (job.status === "done")
    return v.review_count ? (
      <span className="rounded-full bg-amber-900/40 px-2 py-0.5 text-xs font-medium text-amber-300">
        {v.review_count} to review
      </span>
    ) : (
      <span className="rounded-full bg-emerald-900/40 px-2 py-0.5 text-xs text-emerald-300">
        {v.clip_count ?? 0} clips
        {v.exported_count ? ` · ${v.exported_count} exported` : ""}
      </span>
    );
  return (
    <span className="flex items-center gap-1.5 rounded-full bg-amber-900/40 px-2 py-0.5 text-xs text-amber-300">
      <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-amber-400" />
      {job.status === "queued" ? "queued" : `${job.stage} ${job.progress_pct}%`}
    </span>
  );
}

export default function LibraryPage() {
  const [videos, setVideos] = useState<Video[] | null>(null);
  const [error, setError] = useState("");
  const [confirming, setConfirming] = useState<string | null>(null);
  const toast = useToast();
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  const refresh = useCallback(() => {
    api
      .videos()
      .then(setVideos)
      .catch((e) => setError(String(e)));
  }, []);

  useEffect(() => {
    refresh();
    timer.current = setInterval(refresh, 4000);
    return () => {
      if (timer.current) clearInterval(timer.current);
    };
  }, [refresh]);

  const remove = async (v: Video) => {
    setConfirming(null);
    try {
      await api.deleteVideo(v.id);
      toast(`Deleted "${v.title || v.id}"`);
      refresh();
    } catch (e) {
      toast(String(e), "err");
    }
  };

  if (error)
    return (
      <p className="text-red-400">
        Could not reach the AutoClip API — is <code>make dev</code> running?
        <br />
        <span className="text-xs text-neutral-500">{error}</span>
      </p>
    );

  if (!videos)
    return (
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {[...Array(6)].map((_, i) => (
          <div
            key={i}
            className="h-56 animate-pulse rounded-xl bg-neutral-900"
          />
        ))}
      </div>
    );

  return (
    <div>
      <div className="mb-6 flex items-end justify-between">
        <h1 className="text-2xl font-semibold">Library</h1>
        <span className="text-sm text-neutral-500">
          {videos.length} video{videos.length === 1 ? "" : "s"}
        </span>
      </div>

      {videos.length === 0 ? (
        <div className="rounded-xl border border-dashed border-neutral-700 p-16 text-center">
          <p className="mb-3 text-neutral-400">
            No videos yet — add one to find its best moments.
          </p>
          <Link
            href="/new"
            className="rounded-md bg-amber-500 px-4 py-2 font-medium text-neutral-950 hover:bg-amber-400"
          >
            + New video
          </Link>
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {videos.map((v) => (
            <div
              key={v.id}
              className="group relative overflow-hidden rounded-xl border border-neutral-800 bg-neutral-900/40 transition-colors hover:border-neutral-600"
            >
              <Link href={`/videos/${v.id}`} className="block">
                <div className="relative aspect-video bg-neutral-900">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={`/api/videos/${v.id}/thumbnail`}
                    alt=""
                    className="h-full w-full object-cover"
                    onError={(e) => {
                      e.currentTarget.style.display = "none";
                    }}
                  />
                  {v.duration ? (
                    <span className="absolute bottom-2 right-2 rounded bg-black/80 px-1.5 py-0.5 text-xs text-neutral-200">
                      {fmtTime(v.duration)}
                    </span>
                  ) : null}
                </div>
                <div className="p-4">
                  <h3 className="mb-2 line-clamp-2 font-medium leading-snug text-neutral-100">
                    {v.title || v.id}
                  </h3>
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusChip v={v} />
                    <RightsBadge status={v.rights_status} />
                  </div>
                </div>
              </Link>
              <button
                onClick={() => setConfirming(v.id)}
                title="Delete video"
                className="absolute right-2 top-2 rounded-md bg-black/70 px-2 py-1 text-sm text-neutral-300 opacity-0 transition-opacity hover:bg-red-900/90 hover:text-red-200 group-hover:opacity-100"
              >
                ✕
              </button>
              {confirming === v.id && (
                <div className="absolute inset-0 z-10 flex flex-col items-center justify-center gap-3 bg-neutral-950/95 p-4 text-center">
                  <p className="text-sm text-neutral-200">
                    Delete this video, its clips and files?
                  </p>
                  <div className="flex gap-2">
                    <button
                      onClick={() => remove(v)}
                      className="rounded-md bg-red-600 px-4 py-1.5 text-sm font-medium hover:bg-red-500"
                    >
                      Delete
                    </button>
                    <button
                      onClick={() => setConfirming(null)}
                      className="rounded-md border border-neutral-700 px-4 py-1.5 text-sm hover:bg-neutral-800"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
