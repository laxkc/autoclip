"use client";

import { use, useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  api,
  Clip,
  ContentPlan,
  Job,
  Signals,
  Transcript,
  Video,
  VideoProfile,
} from "@/lib/api";
import { cat } from "@/lib/categories";
import ClipCard from "@/components/ClipCard";
import PlanCard from "@/components/PlanCard";
import Heatmap from "@/components/Heatmap";
import RightsBadge from "@/components/RightsBadge";

// categories ordered by their best clip's score, clips sorted inside each
function groupByCategory(clips: Clip[]): [string, Clip[]][] {
  const groups = new Map<string, Clip[]>();
  for (const c of [...clips].sort((a, b) => b.score - a.score)) {
    const g = groups.get(c.clip_type) ?? [];
    g.push(c);
    groups.set(c.clip_type, g);
  }
  return [...groups.entries()];
}

function ProfilePanel({ profile }: { profile: VideoProfile }) {
  return (
    <details className="mb-8 rounded-xl border border-neutral-800 bg-neutral-900/40">
      <summary className="cursor-pointer px-5 py-3.5 text-sm">
        <span className="font-medium text-neutral-200">
          What the AI understood
        </span>
        <span className="ml-2 text-neutral-500">
          {profile.video_kind} · {profile.categories.length} categories invented
        </span>
      </summary>
      <div className="border-t border-neutral-800 px-5 py-4 text-sm">
        <p className="mb-1 text-neutral-300">{profile.summary}</p>
        <p className="mb-4 text-xs text-neutral-500">
          Audience: {profile.audience}
          {profile.tone ? ` · Tone: ${profile.tone}` : ""}
        </p>
        <div className="grid gap-3 sm:grid-cols-2">
          {profile.categories.map((pc) => (
            <div
              key={pc.slug}
              className="rounded-lg border border-neutral-800 p-3"
            >
              <span
                className={`rounded-full border px-2 py-0.5 text-xs font-medium ${cat(pc.slug, pc.label).chip}`}
              >
                {pc.label}
              </span>
              <p className="mt-2 text-xs text-neutral-400">{pc.description}</p>
              <p className="mt-1 text-xs text-neutral-500">
                Why it engages: {pc.engagement}
              </p>
            </div>
          ))}
        </div>
      </div>
    </details>
  );
}

function MineButton({
  videoId,
  slug,
  onDone,
}: {
  videoId: string;
  slug: string;
  onDone: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const mine = async () => {
    setBusy(true);
    setNote("");
    try {
      const { job_id } = await api.mineLine(videoId, slug);
      for (;;) {
        const job = await api.job(job_id);
        if (job.status === "done") break;
        if (job.status === "failed") throw new Error(job.error);
        await new Promise((r) => setTimeout(r, 2500));
      }
      onDone();
    } catch (e) {
      setNote(String(e).slice(0, 120));
    } finally {
      setBusy(false);
    }
  };
  return (
    <span className="flex items-center gap-2">
      <button
        onClick={mine}
        disabled={busy}
        title="Ask the AI to dig deeper into this line"
        className="rounded-md border border-neutral-700 px-2.5 py-0.5 text-xs text-neutral-300 transition-colors hover:border-amber-500 hover:text-amber-300 disabled:opacity-50"
      >
        {busy ? "mining…" : "⛏ mine more"}
      </button>
      {note && <span className="text-xs text-red-400">{note}</span>}
    </span>
  );
}

const STAGES = [
  "download",
  "ingest",
  "audio",
  "transcribe",
  "scenes",
  "signals",
  "profile",
  "candidates",
  "scoring",
];

export default function VideoPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const [video, setVideo] = useState<Video | null>(null);
  const [processJob, setProcessJob] = useState<Job | null>(null);
  const [clips, setClips] = useState<Clip[]>([]);
  const [signals, setSignals] = useState<Signals | null>(null);
  const [transcript, setTranscript] = useState<Transcript | null>(null);
  const [profile, setProfile] = useState<VideoProfile | null>(null);
  const [plans, setPlans] = useState<ContentPlan[]>([]);
  const [error, setError] = useState("");
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  const wordTimes = useMemo(() => {
    if (!transcript) return [];
    const times: number[] = [];
    for (const seg of transcript.segments)
      for (const w of seg.words) times.push(w.start, w.end);
    return times.sort((a, b) => a - b);
  }, [transcript]);

  const refresh = useCallback(async () => {
    try {
      const [v, jobs] = await Promise.all([api.video(id), api.jobs(id)]);
      setVideo(v);
      const proc = jobs.find((j) => j.kind === "process") ?? null;
      setProcessJob(proc);
      if (proc?.status === "done") {
        setClips(await api.clips(id));
        api
          .signals(id)
          .then(setSignals)
          .catch(() => {});
        api
          .transcript(id)
          .then(setTranscript)
          .catch(() => {});
        api
          .profile(id)
          .then(setProfile)
          .catch(() => {});
        api
          .plans(id)
          .then(setPlans)
          .catch(() => {});
        if (timer.current) {
          clearInterval(timer.current);
          timer.current = null;
        }
      }
    } catch (e) {
      setError(String(e));
      if (timer.current) clearInterval(timer.current);
    }
  }, [id]);

  useEffect(() => {
    refresh();
    timer.current = setInterval(refresh, 2500);
    return () => {
      if (timer.current) clearInterval(timer.current);
    };
  }, [refresh]);

  if (error) return <p className="text-red-400">{error}</p>;
  if (!video) return <p className="text-neutral-400">Loading…</p>;

  const processing =
    processJob && ["queued", "running"].includes(processJob.status);
  const failed = processJob?.status === "failed";
  const renderAllowed = video.rights_status !== "analysis_only";

  return (
    <div>
      <div className="mb-2 flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-semibold">{video.title || video.id}</h1>
        <RightsBadge status={video.rights_status} />
      </div>
      {video.rights_note && (
        <p className="mb-6 text-sm text-neutral-500">{video.rights_note}</p>
      )}

      {processing && processJob && (
        <div className="rounded-lg border border-neutral-800 bg-neutral-900/40 p-6">
          <div className="mb-3 flex justify-between text-sm">
            <span className="text-neutral-300">
              Processing — {processJob.stage || "starting"}…
            </span>
            <span className="text-neutral-500">
              {processJob.progress_pct}%
            </span>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-neutral-800">
            <div
              className="h-full rounded-full bg-amber-500 transition-all"
              style={{ width: `${Math.max(3, processJob.progress_pct)}%` }}
            />
          </div>
          <div className="mt-4 flex flex-wrap gap-2 text-xs">
            {STAGES.map((s) => {
              const idx = STAGES.indexOf(processJob.stage);
              const here = STAGES.indexOf(s);
              return (
                <span
                  key={s}
                  className={`rounded-full px-2 py-1 ${
                    here < idx
                      ? "bg-emerald-900/50 text-emerald-300"
                      : here === idx
                        ? "bg-amber-900/50 text-amber-300"
                        : "bg-neutral-900 text-neutral-600"
                  }`}
                >
                  {s}
                </span>
              );
            })}
          </div>
          <p className="mt-4 text-xs text-neutral-500">
            {processJob.status === "queued"
              ? "Waiting for the worker — another video is processing ahead of this one."
              : "Transcription dominates processing time — expect roughly ⅓–½ of the video's length in total. Progress updates live during transcription. You can leave this page and come back."}
          </p>
        </div>
      )}

      {failed && (
        <div className="rounded-lg border border-red-900 bg-red-950/40 p-6 text-sm text-red-300">
          Processing failed: {processJob?.error}
        </div>
      )}

      {!processing && !failed && processJob && (
        <>
          {profile && <ProfilePanel profile={profile} />}
          {signals && video.duration ? (
            <div className="mb-8">
              <h2 className="mb-2 text-sm font-medium text-neutral-400">
                Interest timeline (motion + audio) with selected moments
              </h2>
              <Heatmap
                signals={signals}
                clips={clips}
                duration={video.duration}
              />
            </div>
          ) : null}

          <h2 className="mb-4 text-lg font-semibold">
            Detected clips{" "}
            <span className="text-sm font-normal text-neutral-500">
              ({clips.length})
            </span>
          </h2>
          {clips.length === 0 ? (
            <p className="text-neutral-400">
              No clips detected for this video.
            </p>
          ) : (
            <div className="space-y-8">
              {groupByCategory(clips).map(([type, group]) => (
                <section key={type}>
                  <h3 className="mb-3 flex items-center gap-2 text-sm font-medium">
                    <span
                      className={`rounded-full border px-2.5 py-0.5 text-xs ${cat(type, group[0]?.category_label).chip}`}
                    >
                      {cat(type, group[0]?.category_label).label}
                    </span>
                    {(() => {
                      const quota =
                        profile?.categories.find((c) => c.slug === type)
                          ?.quota ?? 0;
                      const under = quota > 0 && group.length < quota;
                      return (
                        <span
                          className={
                            under ? "text-amber-400" : "text-neutral-500"
                          }
                        >
                          {group.length}
                          {quota ? `/${quota}` : ""} clip
                          {group.length === 1 && !quota ? "" : "s"}
                          {under ? " ⚠" : ""}
                        </span>
                      );
                    })()}
                    {profile && transcript?.segments.length ? (
                      <MineButton videoId={id} slug={type} onDone={refresh} />
                    ) : null}
                  </h3>
                  {plans
                    .filter((p) => p.category_slug === type)
                    .map((p) => (
                      <PlanCard
                        key={p.id}
                        plan={p}
                        renderAllowed={renderAllowed}
                        onChanged={refresh}
                      />
                    ))}
                  <div className="space-y-4">
                    {group.map((c) => (
                      <ClipCard
                        key={c.id}
                        clip={c}
                        renderAllowed={renderAllowed}
                        onChanged={refresh}
                        wordTimes={wordTimes}
                      />
                    ))}
                  </div>
                </section>
              ))}
            </div>
          )}
        </>
      )}

      {!processJob && (
        <p className="text-neutral-400">
          No processing job found for this video.
        </p>
      )}
    </div>
  );
}
