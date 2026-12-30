import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { Chart } from "../types/analytics";
import { compact, formatCell } from "./format";

const axis = { fill: "currentColor", fontSize: 12 };
const short = (label: string) => (label.length > 16 ? `${label.slice(0, 15)}…` : label);
const tooltip = (
  <Tooltip
    isAnimationActive={false}
    formatter={(value) => formatCell(Number(value), "number")}
    contentStyle={{ background: "#0b1440", border: "1px solid #6366f1", borderRadius: 8 }}
    labelStyle={{ color: "#e2e8f0" }}
    itemStyle={{ color: "#e2e8f0" }}
    cursor={{ fill: "rgb(100 116 139 / 0.15)", stroke: "rgb(100 116 139 / 0.4)" }}
  />
);

/** Bar and line charts hold one series. Results are drawn still, never animated. */
export default function ResultChart({ chart, title }: { chart: Chart; title: string }) {
  const series = chart.series[0];
  if (!series) return null;
  const data = chart.labels.map((label, index) => ({ label, value: series.values[index] ?? null }));

  return (
    <figure aria-label={`Chart: ${title}`} className="text-slate-600 dark:text-slate-300">
      <figcaption className="mb-1 text-xs">{series.name}</figcaption>
      {chart.type === "line" ? (
        <ResponsiveContainer width="100%" height={280} initialDimension={{ width: 600, height: 280 }}>
          <LineChart data={data} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
            <CartesianGrid vertical={false} stroke="currentColor" strokeOpacity={0.15} />
            <XAxis dataKey="label" tick={axis} minTickGap={24} />
            <YAxis tick={axis} tickFormatter={compact} width={56} />
            {tooltip}
            <Line
              dataKey="value"
              name={series.name}
              stroke="var(--chart-main)"
              strokeWidth={2}
              dot={data.length <= 40 ? { r: 4, fill: "var(--chart-main)" } : false}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      ) : (
        // Horizontal bars, so that long category names stay readable on a phone.
        <ResponsiveContainer
          width="100%"
          height={data.length * 28 + 40}
          initialDimension={{ width: 600, height: data.length * 28 + 40 }}
        >
          <BarChart data={data} layout="vertical" margin={{ top: 0, right: 16, left: 0, bottom: 0 }}>
            <CartesianGrid horizontal={false} stroke="currentColor" strokeOpacity={0.15} />
            <XAxis type="number" tick={axis} tickFormatter={compact} />
            <YAxis
              type="category"
              dataKey="label"
              tick={axis}
              tickFormatter={short}
              width={120}
              interval={0}
            />
            {tooltip}
            <Bar
              dataKey="value"
              name={series.name}
              barSize={18}
              radius={[0, 4, 4, 0]}
              isAnimationActive={false}
            >
              {data.map((row) => (
                <Cell
                  key={row.label}
                  fill={(row.value ?? 0) < 0 ? "var(--chart-negative)" : "var(--chart-main)"}
                />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      )}
    </figure>
  );
}
