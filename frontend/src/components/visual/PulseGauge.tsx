interface Props {
  /** 0 to 1. Pass a real value, or omit it for a purely decorative ring. */
  value?: number;
  label: string;
  caption?: string;
}

/** Donut with a softly pulsing arc and a light streak gliding round its edge. */
export default function PulseGauge({ value, label, caption }: Props) {
  const arc = (value ?? 0.72) * 100;
  return (
    <div role="img" aria-label={label} className="relative mx-auto size-32">
      <svg viewBox="0 0 100 100" className="size-full -rotate-90">
        <circle cx="50" cy="50" r="40" fill="none" strokeWidth="9" className="stroke-slate-500/20" />
        <circle
          cx="50"
          cy="50"
          r="40"
          fill="none"
          strokeWidth="9"
          pathLength="100"
          strokeDasharray={`${arc} 100`}
          className="anim-breathe stroke-violet-500"
        />
        <circle
          cx="50"
          cy="50"
          r="46"
          fill="none"
          strokeWidth="1.5"
          pathLength="100"
          strokeDasharray="14 86"
          strokeLinecap="round"
          className="anim-orbit stroke-cyan-300"
        />
      </svg>
      {caption && (
        <span className="absolute inset-0 flex items-center justify-center text-lg font-semibold">
          {caption}
        </span>
      )}
    </div>
  );
}
