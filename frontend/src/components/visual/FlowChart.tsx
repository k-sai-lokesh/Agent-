import { useId } from "react";

const WIDTH = 300;
const HEIGHT = 90;
const colors = { violet: "#a855f7", cyan: "#22d3ee", blue: "#3b82f6" };

/** One wavelength is exactly WIDTH, so sliding by WIDTH loops without a visible seam. */
function wavePath(seed: number): string {
  const points: string[] = [];
  for (let x = 0; x <= WIDTH * 2; x += 6) {
    const t = (x / WIDTH) * Math.PI * 2;
    const y =
      HEIGHT * 0.55 -
      18 * Math.sin(t + seed) -
      10 * Math.sin(3 * t + seed * 2) -
      5 * Math.sin(7 * t + seed * 3);
    points.push(`${x},${y.toFixed(1)}`);
  }
  return `M${points.join(" L")}`;
}

/**
 * Decorative motion only. It shows no data, so it must not be used to present results.
 */
export default function FlowChart({
  color,
  seed,
}: {
  color: keyof typeof colors;
  seed: number;
}) {
  const id = useId();
  const path = wavePath(seed);
  return (
    <svg
      viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
      preserveAspectRatio="none"
      aria-hidden="true"
      className="h-24 w-full overflow-hidden"
    >
      <defs>
        <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={colors[color]} stopOpacity="0.55" />
          <stop offset="1" stopColor={colors[color]} stopOpacity="0" />
        </linearGradient>
      </defs>
      <g className="anim-flow">
        <path d={`${path} L${WIDTH * 2},${HEIGHT} L0,${HEIGHT} Z`} fill={`url(#${id})`} />
        <path
          d={path}
          fill="none"
          stroke={colors[color]}
          strokeWidth="1.5"
          vectorEffect="non-scaling-stroke"
        />
        <path
          d={path}
          className="anim-shimmer"
          fill="none"
          stroke="white"
          strokeWidth="1.5"
          strokeDasharray="24 276"
          vectorEffect="non-scaling-stroke"
        />
      </g>
    </svg>
  );
}
