// Client-side API helpers. Everything goes through /api/* which Next
// rewrites to the FastAPI backend (see next.config.ts).

export type Video = {
  id: string;
  title: string;
  source_type: string;
  source_url: string | null;
  file_path: string | null;
  duration: number | null;
  fps: number | null;
  width: number | null;
  height: number | null;
  rights_status: "owned" | "permitted" | "cc" | "analysis_only";
  rights_note: string;
  created_at: string;
  latest_job?: Job | null;
  clip_count?: number;
  exported_count?: number;
  review_count?: number;
};

export type ExportClip = Clip & { video_title: string };

export type Job = {
  id: number;
  video_id: string;
  kind: "process" | "render";
  stage: string;
  status: "queued" | "running" | "done" | "failed";
  progress_pct: number;
  error: string;
  params: Record<string, unknown>;
  created_at: string;
};

export type Clip = {
  id: number;
  video_id: string;
  candidate_id: number;
  start_time: number;
  end_time: number;
  clip_type: string;
  category_label: string;
  layout: "crop" | "blur" | "headline" | "stack";
  caption_style: "hormozi" | "karaoke" | "minimal";
  template: string;
  caption_preset: string;
  color_preset: string;
  effects: {
    music?: string | null;
    punch_zoom?: boolean;
    caption_lang?: string | null;
    spotlight?: boolean;
    bg_blur?: boolean;
    trails?: boolean;
    subject_follow?: boolean;
    motion?: string | null;
    audio?: string | null;
    dub_lang?: string | null;
    dub_voice?: string | null;
    dub_style?: string | null;
  };
  score: number;
  score_breakdown: Record<string, number>;
  hook: string;
  caption: string;
  title_suggestion: string;
  reason: string;
  status: "candidate" | "approved" | "rejected" | "exported";
  render_path: string | null;
  render_settings?: { crop_x_offset?: number; layout_rendered?: string };
};

export type Signals = {
  seconds: number;
  columns: Record<string, number[]>;
};

export type VideoProfile = {
  video_kind: string;
  audience: string;
  tone: string;
  summary: string;
  categories: {
    slug: string;
    label: string;
    description: string;
    engagement: string;
    quota?: number;
  }[];
  signal_emphasis: Record<string, number>;
};

export type ContentPlan = {
  id: number;
  video_id: string;
  category_slug: string;
  category_label: string;
  kind: "compilation" | "series";
  title: string;
  hook: string;
  segments: { clip_id: number; start: number; end: number; beat_note: string }[];
  reasoning: string;
  status: "proposed" | "rendered";
  render_paths: string[];
};

export type Transcript = {
  language: string;
  segments: {
    start: number;
    end: number;
    text: string;
    words: { word: string; start: number; end: number }[];
  }[];
};

async function j<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`${res.status}: ${body.slice(0, 300)}`);
  }
  return res.json();
}

// Large uploads bypass the Next proxy (it caps request bodies at 10MB)
// and go straight to FastAPI, which has CORS enabled for localhost:3000.
const DIRECT_API =
  process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8787";

export type Template = {
  label: string;
  layout: Clip["layout"];
  captions?: {
    font?: string;
    uppercase?: boolean;
    keyword_colors?: string[];
    back_box?: boolean;
  };
  grade?: {
    contrast?: number;
    saturation?: number;
    gamma?: number;
    warmth?: number;
  };
  motion?: { punch_zoom?: boolean };
  music?: string | null;
  effects: Clip["effects"];
};

// ASS &HBBGGRR& -> #rrggbb for template previews
export const assColor = (c?: string) => {
  const m = c?.match(/&H..(..)(..)(..)&?/);
  return m ? `#${m[3]}${m[2]}${m[1]}` : "#facc15";
};

export type CaptionPreset = {
  label: string;
  font?: string;
  uppercase?: boolean;
  fill?: string;
  keyword_colors?: string[];
  back_box?: boolean;
  back_color?: string;
  animation?: string;
};

export type ColorPreset = {
  label: string;
  contrast?: number;
  saturation?: number;
  gamma?: number;
  warmth?: number;
  brightness?: number;
  sh_cool?: number;
  hi_warm?: number;
  vignette?: boolean;
  grain?: number;
};

export type AudioPreset = { label: string; chain?: string };

export type MotionPreset = {
  label: string;
  base_zoom?: number;
  punch?: boolean;
  pulse?: number;
  shake?: number;
};

export const api = {
  presets: () =>
    fetch("/api/presets").then(
      (r) =>
        r.json() as Promise<{
          captions: Record<string, CaptionPreset>;
          colors: Record<string, ColorPreset>;
          motions: Record<string, MotionPreset>;
          audio: Record<string, AudioPreset>;
          voices: Record<string, { label: string }>;
        }>,
    ),
  videos: () => fetch("/api/videos").then((r) => j<Video[]>(r)),
  video: (id: string) => fetch(`/api/videos/${id}`).then((r) => j<Video>(r)),
  jobs: (videoId: string) =>
    fetch(`/api/videos/${videoId}/jobs`).then((r) => j<Job[]>(r)),
  job: (id: number) => fetch(`/api/jobs/${id}`).then((r) => j<Job>(r)),
  clips: (videoId: string) =>
    fetch(`/api/videos/${videoId}/clips`).then((r) => j<Clip[]>(r)),
  signals: (videoId: string) =>
    fetch(`/api/videos/${videoId}/signals`).then((r) => j<Signals>(r)),
  transcript: (videoId: string) =>
    fetch(`/api/videos/${videoId}/transcript`).then((r) => j<Transcript>(r)),
  profile: (videoId: string) =>
    fetch(`/api/videos/${videoId}/profile`).then((r) => j<VideoProfile>(r)),
  plans: (videoId: string) =>
    fetch(`/api/videos/${videoId}/plans`).then((r) => j<ContentPlan[]>(r)),
  renderPlan: (planId: number) =>
    fetch(`/api/plans/${planId}/render`, { method: "POST" }).then((r) =>
      j<{ job_id: number }>(r),
    ),
  patchPlan: (planId: number, segments: ContentPlan["segments"]) =>
    fetch(`/api/plans/${planId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ segments }),
    }).then((r) => j<ContentPlan>(r)),
  mineLine: (videoId: string, slug: string) =>
    fetch(`/api/videos/${videoId}/lines/${slug}/mine`, {
      method: "POST",
    }).then((r) => j<{ job_id: number }>(r)),
  lines: () => fetch("/api/lines").then((r) => j<ExportClip[]>(r)),
  deleteVideo: (videoId: string) =>
    fetch(`/api/videos/${videoId}`, { method: "DELETE" }).then((r) =>
      j<{ deleted: string }>(r),
    ),
  deleteClip: (clipId: number) =>
    fetch(`/api/clips/${clipId}`, { method: "DELETE" }).then((r) =>
      j<{ deleted: number }>(r),
    ),
  exports: () => fetch("/api/exports").then((r) => j<ExportClip[]>(r)),
  regenHook: (clipId: number, style_note = "") =>
    fetch(`/api/clips/${clipId}/regenerate_hook`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ style_note }),
    }).then((r) => j<Clip>(r)),

  upload: (form: FormData) =>
    fetch(`${DIRECT_API}/videos`, { method: "POST", body: form }).then((r) =>
      j<{ video_id: string; job_id: number }>(r),
    ),
  youtube: (body: {
    url: string;
    claim: string;
    preset?: string;
    focus_hint?: string;
  }) =>
    fetch("/api/videos/youtube", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then((r) =>
      j<{
        video_id: string;
        job_id: number;
        rights_status: string;
        render_allowed: boolean;
      }>(r),
    ),
  render: (clipId: number) =>
    fetch(`/api/clips/${clipId}/render`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    }).then((r) => j<{ job_id: number }>(r)),
  feedback: (
    clipId: number,
    decision: "approved" | "rejected" | "edited",
    edit_delta: Record<string, unknown> = {},
  ) =>
    fetch(`/api/clips/${clipId}/feedback`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ decision, edit_delta }),
    }).then((r) => j<Clip>(r)),
};

export type Settings = {
  caption_style_default: "hormozi" | "karaoke" | "minimal";
  motion_zoom: boolean;
  progress_bar: boolean;
};

export const settingsApi = {
  get: () => fetch("/api/settings").then((r) => j<Settings>(r)),
  patch: (delta: Partial<Settings>) =>
    fetch("/api/settings", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(delta),
    }).then((r) => j<Settings>(r)),
};

export const fmtTime = (sec: number) => {
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
};

export const RIGHTS_LABELS: Record<Video["rights_status"], string> = {
  owned: "Owned",
  permitted: "Permitted",
  cc: "Creative Commons",
  analysis_only: "Analysis only",
};
