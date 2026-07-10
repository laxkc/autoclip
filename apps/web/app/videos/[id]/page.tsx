"use client";

import {
  use,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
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
import Link from "next/link";
import { cat } from "@/lib/categories";
import ClipDetail from "@/components/ClipDetail";
import ClipRow from "@/components/ClipRow";
import Heatmap from "@/components/Heatmap";
import PlanCard from "@/components/PlanCard";
import { AlertTriangle } from "lucide-react";
import RightsBadge from "@/components/RightsBadge";
import { useToast } from "@/components/Toast";

// categories ordered by their best clip's score; undecided clips first
// inside each line, rejected sink to the bottom
function groupByCategory(clips: Clip[]): [string, Clip[]][] {
  const rank = (c: Clip) => (c.status === "rejected" ? 1 : 0);
  const groups = new Map<string, Clip[]>();
  for (const c of [...clips].sort(
    (a, b) => rank(a) - rank(b) || b.score - a.score,
  )) {
    const g = groups.get(c.clip_type) ?? [];
    g.push(c);
    groups.set(c.clip_type, g);
  }
  return [...groups.entries()];
}

function ProfilePanel({ profile }: { profile: VideoProfile }) {
  return (
    <details className="mb-4 rounded-xl border border-neutral-800 bg-neutral-900/40">
      <summary className="cursor-pointer px-4 py-2.5 text-sm">
        <span className="font-medium text-neutral-200">
          What the AI understood
        </span>
        <span className="ml-2 text-neutral-500">
          {profile.video_kind} · {profile.categories.length} categories
        </span>
      </summary>
      <div className="border-t border-neutral-800 px-4 py-3 text-sm">
        <p className="mb-1 text-neutral-300">{profile.summary}</p>
        <p className="mb-3 text-xs text-neutral-500">
          Audience: {profile.audience}
          {profile.tone ? ` · Tone: ${profile.tone}` : ""}
        </p>
        <div className="grid gap-2 sm:grid-cols-2">
          {profile.categories.map((pc) => (
            <div
              key={pc.slug}
              className="rounded-lg border border-neutral-800 p-2.5"
            >
              <span
                className={`rounded-full border px-2 py-0.5 text-xs font-medium ${cat(pc.slug, pc.label).chip}`}
              >
                {pc.label}
              </span>
              <p className="mt-1.5 text-xs text-neutral-400">
                {pc.description}
              </p>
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
  const toast = useToast();
  const mine = async () => {
    setBusy(true);
    try {
      const { job_id } = await api.mineLine(videoId, slug);
      for (;;) {
        const job = await api.job(job_id);
        if (job.status === "done") break;
        if (job.status === "failed") throw new Error(job.error);
        await new Promise((r) => setTimeout(r, 2500));
      }
      toast("New clips mined");
      onDone();
    } catch (e) {
      toast(String(e).slice(0, 140), "err");
    } finally {
      setBusy(false);
    }
  };
  return (
    <button
      onClick={mine}
      disabled={busy}
      title="Ask the AI to dig deeper into this line"
      className="rounded-md border border-neutral-700 px-2.5 py-0.5 text-xs text-neutral-300 transition-colors hover:border-amber-500 hover:text-amber-300 disabled:opacity-50"
    >
      {busy ? "mining…" : "mine more"}
    </button>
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
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [watermark, setWatermark] = useState<{ detected: boolean } | null>(
    null,
  );
  const [error, setError] = useState("");
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const extrasLoaded = useRef(false);
  const toast = useToast();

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
        api.plans(id).then(setPlans).catch(() => {});
        if (!extrasLoaded.current) {
          extrasLoaded.current = true;
          api.signals(id).then(setSignals).catch(() => {});
          api.transcript(id).then(setTranscript).catch(() => {});
          api.profile(id).then(setProfile).catch(() => {});
          fetch(`/api/videos/${id}/watermark`)
            .then((r) => (r.ok ? r.json() : null))
            .then(setWatermark)
            .catch(() => {});
        }
      }
    } catch (e) {
      setError(String(e));
      if (timer.current) clearInterval(timer.current);
    }
  }, [id]);

  // keep polling (4s) even after processing — background renders and
  // mining land without a manual reload
  useEffect(() => {
    refresh();
    timer.current = setInterval(refresh, 4000);
    return () => {
      if (timer.current) clearInterval(timer.current);
    };
  }, [refresh]);

  const grouped = useMemo(() => groupByCategory(clips), [clips]);
  const flat = useMemo(() => grouped.flatMap(([, g]) => g), [grouped]);
  const selected = flat.find((c) => c.id === selectedId) ?? flat[0] ?? null;

  const approveClip = useCallback(
    async (clip: Clip) => {
      try {
        await api.render(clip.id);
        toast("Approved — rendering in background");
        refresh();
      } catch (e) {
        toast(String(e), "err");
      }
    },
    [refresh, toast],
  );

  const rejectClip = useCallback(
    async (clip: Clip) => {
      try {
        await api.feedback(clip.id, "rejected");
        refresh();
      } catch (e) {
        toast(String(e), "err");
      }
    },
    [refresh, toast],
  );

  // triage keyboard: ↑/↓ or J/K select, A approve, R reject (Space is the
  // preview player's); disabled while typing in a field
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (document.activeElement?.tagName ?? "").toLowerCase();
      if (tag === "input" || tag === "textarea" || !selected) return;
      const idx = flat.findIndex((c) => c.id === selected.id);
      if (e.key === "ArrowDown" || e.key === "j") {
        e.preventDefault();
        if (idx < flat.length - 1) setSelectedId(flat[idx + 1].id);
      } else if (e.key === "ArrowUp" || e.key === "k") {
        e.preventDefault();
        if (idx > 0) setSelectedId(flat[idx - 1].id);
      } else if (e.key === "a" && video?.rights_status !== "analysis_only") {
        approveClip(selected);
      } else if (e.key === "r") {
        rejectClip(selected);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [flat, selected, video, approveClip, rejectClip]);

  if (error) return <p className="text-red-400">{error}</p>;
  if (!video) return <p className="text-neutral-400">Loading…</p>;

  const processing =
    processJob && ["queued", "running"].includes(processJob.status);
  const failed = processJob?.status === "failed";
  const renderAllowed = video.rights_status !== "analysis_only";
  const undecided = clips.filter((c) => c.status === "candidate").length;

  return (
    <div>
      <p className="mb-1 text-xs text-neutral-500">
        <Link href="/" className="hover:text-neutral-300">
          Library
        </Link>{" "}
        / <span className="text-neutral-400">{video.title || video.id}</span>
      </p>
      <div className="mb-1 flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-semibold">{video.title || video.id}</h1>
        <RightsBadge status={video.rights_status} />
        {undecided > 0 && (
          <span className="rounded-full bg-amber-900/40 px-2.5 py-0.5 text-xs text-amber-300">
            {undecided} to review
          </span>
        )}
        {watermark?.detected && (
          <span
            title="The source carries a static logo/watermark — exported clips will include it. AutoClip detects marks but never removes them."
            className="flex cursor-help items-center gap-1 rounded-full border border-amber-800/60 bg-amber-950/40 px-2.5 py-0.5 text-xs text-amber-300"
          >
            <AlertTriangle size={12} /> watermark in source
          </span>
        )}
      </div>
      {video.rights_note && (
        <p className="mb-4 text-xs text-neutral-500">{video.rights_note}</p>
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
              : "Transcription dominates processing time — expect roughly ⅓–½ of the video's length in total. Progress updates live. You can leave this page and come back."}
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
            <div className="mb-4">
              <p className="mb-1 text-xs text-neutral-500">
                Interest timeline · selected moments
              </p>
              <Heatmap
                signals={signals}
                clips={clips}
                duration={video.duration}
              />
            </div>
          ) : null}
        <div className="grid gap-5 lg:grid-cols-[280px_minmax(0,1fr)]">
          <div className="lg:max-h-[calc(100vh-8rem)] lg:overflow-y-auto lg:pr-1">
            {clips.length === 0 ? (
              <p className="text-neutral-400">
                No clips detected for this video.
              </p>
            ) : (
              <div className="space-y-4">
                {grouped.map(([type, group]) => {
                  const quota =
                    profile?.categories.find((c) => c.slug === type)?.quota ??
                    0;
                  const live = group.filter((c) => c.status !== "rejected");
                  const under = quota > 0 && live.length < quota;
                  return (
                    <section key={type}>
                      <h3 className="mb-1.5 flex items-center gap-1.5 text-sm font-medium">
                        <span
                          className={`truncate rounded-full border px-2 py-0.5 text-[10px] ${cat(type, group[0]?.category_label).chip}`}
                        >
                          {cat(type, group[0]?.category_label).label}
                        </span>
                        <span
                          className={`text-[10px] ${
                            under ? "text-amber-400" : "text-neutral-500"
                          }`}
                        >
                          {live.length}
                          {quota ? `/${quota}` : ""}{under ? " ⚠" : ""}
                        </span>
                        {profile && transcript?.segments.length ? (
                          <MineButton
                            videoId={id}
                            slug={type}
                            onDone={refresh}
                          />
                        ) : null}
                        {group.some((c) => c.render_path) && (
                          <a
                            href={`/api/videos/${id}/lines/${type}/zip`}
                            title="Download all rendered clips in this line (bit-identical files, zero re-encoding)"
                            className="ml-auto rounded-md border border-neutral-700 px-2.5 py-0.5 text-xs text-neutral-300 transition-colors hover:border-amber-500 hover:text-amber-300"
                          >
                            ↓ (
                            {group.filter((c) => c.render_path).length})
                          </a>
                        )}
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
                      <div className="space-y-1">
                        {group.map((c) => (
                          <ClipRow
                            key={c.id}
                            clip={c}
                            selected={selected?.id === c.id}
                            onSelect={() => setSelectedId(c.id)}
                            onApprove={() => approveClip(c)}
                            onReject={() => rejectClip(c)}
                          />
                        ))}
                      </div>
                    </section>
                  );
                })}
              </div>
            )}
          </div>

          <div className="min-w-0">
            {selected ? (
              <ClipDetail
                key={selected.id}
                clip={selected}
                renderAllowed={renderAllowed}
                onChanged={refresh}
                wordTimes={wordTimes}
                transcript={transcript}
              />
            ) : (
              <p className="text-sm text-neutral-500">
                Select a clip to preview and edit it.
              </p>
            )}
          </div>
        </div>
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
