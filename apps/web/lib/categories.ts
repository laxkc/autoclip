// Categories are invented per-video by the AI (docs/08) — colors come from
// a fixed palette assigned by a stable hash of the slug, so the same
// category always renders the same color.
const PALETTE = [
  { chip: "bg-amber-500/15 text-amber-300 border-amber-500/40", bar: "bg-amber-400" },
  { chip: "bg-rose-500/15 text-rose-300 border-rose-500/40", bar: "bg-rose-400" },
  { chip: "bg-sky-500/15 text-sky-300 border-sky-500/40", bar: "bg-sky-400" },
  { chip: "bg-violet-500/15 text-violet-300 border-violet-500/40", bar: "bg-violet-400" },
  { chip: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40", bar: "bg-emerald-400" },
  { chip: "bg-orange-500/15 text-orange-300 border-orange-500/40", bar: "bg-orange-400" },
  { chip: "bg-pink-500/15 text-pink-300 border-pink-500/40", bar: "bg-pink-400" },
  { chip: "bg-teal-500/15 text-teal-300 border-teal-500/40", bar: "bg-teal-400" },
];

function hash(s: string): number {
  let h = 0;
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0;
  return Math.abs(h);
}

export function prettify(slug: string): string {
  return slug
    .replace(/[-_]+/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

export function cat(slug: string, label?: string) {
  const p = PALETTE[hash(slug || "other") % PALETTE.length];
  return { label: label || prettify(slug || "Other"), ...p };
}
