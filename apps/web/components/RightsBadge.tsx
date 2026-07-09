import { RIGHTS_LABELS, Video } from "@/lib/api";

const COLORS: Record<Video["rights_status"], string> = {
  owned: "bg-emerald-900/60 text-emerald-300 border-emerald-700",
  permitted: "bg-sky-900/60 text-sky-300 border-sky-700",
  cc: "bg-indigo-900/60 text-indigo-300 border-indigo-700",
  analysis_only: "bg-red-900/60 text-red-300 border-red-700",
};

export default function RightsBadge({
  status,
}: {
  status: Video["rights_status"];
}) {
  return (
    <span
      className={`inline-block rounded-full border px-2 py-0.5 text-xs ${COLORS[status]}`}
    >
      {RIGHTS_LABELS[status]}
    </span>
  );
}
