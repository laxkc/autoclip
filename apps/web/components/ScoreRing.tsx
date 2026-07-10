"use client";

// Circular score indicator (docs/12) — the at-a-glance quality signal.
// Bands: green ≥8, amber ≥6.5, neutral below.
export default function ScoreRing({
  score,
  size = 34,
}: {
  score: number;
  size?: number;
}) {
  const r = (size - 5) / 2;
  const c = 2 * Math.PI * r;
  const frac = Math.max(0, Math.min(1, score / 10));
  const colour =
    score >= 8 ? "#34d399" : score >= 6.5 ? "#fbbf24" : "#737373";
  return (
    <svg
      width={size}
      height={size}
      viewBox={`0 0 ${size} ${size}`}
      className="shrink-0 -rotate-90"
      aria-label={`score ${score.toFixed(1)}`}
    >
      <circle
        cx={size / 2}
        cy={size / 2}
        r={r}
        fill="none"
        stroke="#262626"
        strokeWidth="3"
      />
      <circle
        cx={size / 2}
        cy={size / 2}
        r={r}
        fill="none"
        stroke={colour}
        strokeWidth="3"
        strokeLinecap="round"
        strokeDasharray={`${c * frac} ${c}`}
      />
      <text
        x="50%"
        y="50%"
        dominantBaseline="central"
        textAnchor="middle"
        fill={colour}
        fontSize={size * 0.34}
        fontWeight="700"
        className="origin-center rotate-90"
      >
        {score.toFixed(1)}
      </text>
    </svg>
  );
}
