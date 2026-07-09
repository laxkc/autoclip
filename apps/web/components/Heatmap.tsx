"use client";

import { Clip, Signals } from "@/lib/api";

// Signal heat-map strip: interest per second (motion + audio energy),
// with amber markers over the selected clip windows. Shows WHY moments
// were picked (docs/02).
export default function Heatmap({
  signals,
  clips,
  duration,
}: {
  signals: Signals;
  clips: Clip[];
  duration: number;
}) {
  const motion = signals.columns.motion ?? [];
  const energy = signals.columns.audio_energy ?? [];
  const n = signals.seconds;
  const buckets = Math.min(n, 300);
  const per = n / buckets;

  const values: number[] = [];
  for (let b = 0; b < buckets; b++) {
    const lo = Math.floor(b * per);
    const hi = Math.max(lo + 1, Math.floor((b + 1) * per));
    let m = 0;
    for (let i = lo; i < hi && i < n; i++) {
      m = Math.max(m, 0.6 * (motion[i] ?? 0) + 0.4 * (energy[i] ?? 0));
    }
    values.push(m);
  }

  return (
    <div className="relative">
      <div className="flex h-12 items-end gap-px overflow-hidden rounded-md bg-neutral-900">
        {values.map((v, i) => (
          <div
            key={i}
            className="flex-1 bg-sky-500/70"
            style={{ height: `${Math.max(4, v * 100)}%` }}
          />
        ))}
      </div>
      {clips.map((c) => (
        <div
          key={c.id}
          title={`${c.clip_type} (${c.score.toFixed(1)})`}
          className="absolute top-0 h-full rounded-sm border border-amber-400/80 bg-amber-400/20"
          style={{
            left: `${(c.start_time / duration) * 100}%`,
            width: `${((c.end_time - c.start_time) / duration) * 100}%`,
          }}
        />
      ))}
    </div>
  );
}
