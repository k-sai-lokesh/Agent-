import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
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

// A forecast chart: what happened, what is expected, and the likely range around it.
const styles: Record<string, { stroke: string; dash?: string; width: number }> = {
  Actual: { stroke: "var(--chart-main)", width: 2 },
  Forecast: { stroke: "var(--chart-second)", width: 2 },
  Low: { stroke: "var(--chart-second)", dash: "4 4", width: 1 },
  High: { stroke: "var(--chart-second)", dash: "4 4", width: 1 },
};

function SeriesLines({ chart, title }: { chart: Chart; title: string }) {
  const data = chart.labels.map((label, index) => ({
    label,
    ...Object.fromEntries(chart.series.map((s) => [s.name, s.values[index] ?? null])),
  }));
  return (
    <figure aria-label={`Chart: ${title}`} className="text-slate-600 dark:text-slate-300">
      <figcaption className="mb-1 text-xs">
        {chart.series.map((s) => s.name).join(", ")}. Dashed lines mark the likely range.
      </figcaption>
      <ResponsiveContainer width="100%" height={300} initialDimension={{ width: 600, height: 300 }}>
        <LineChart data={data} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke="currentColor" strokeOpacity={0.15} />
          <XAxis dataKey="label" tick={axis} minTickGap={24} />
          <YAxis tick={axis} tickFormatter={compact} width={56} />
          {tooltip}
          <Legend formatter={(name) => <span className="text-xs">{name}</span>} />
          {chart.series.map((s) => (
            <Line
              key={s.name}
              dataKey={s.name}
              stroke={styles[s.name]?.stroke ?? "var(--chart-main)"}
              strokeDasharray={styles[s.name]?.dash}
              strokeWidth={styles[s.name]?.width ?? 2}
              legendType="plainline"
              dot={false}
              isAnimationActive={false}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </figure>
  );
}

/** Results are drawn still, never animated. */
export default function ResultChart({ chart, title }: { chart: Chart; title: string }) {
  const series = chart.series[0];
  if (!series) return null;
  if (chart.series.length > 1) return <SeriesLines chart={chart} title={title} />;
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
