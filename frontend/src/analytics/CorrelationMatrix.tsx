import type { Chart } from "../types/analytics";

/** Blue for moving together, red for moving apart; paler means weaker. The value is printed. */
function shade(r: number | null): string | undefined {
  if (r === null) return undefined;
  const pole = r < 0 ? "var(--chart-negative)" : "var(--chart-main)";
  return `color-mix(in srgb, ${pole} ${Math.round(Math.abs(r) * 55)}%, transparent)`;
}

export default function CorrelationMatrix({ chart }: { chart: Chart }) {
  return (
    <div role="region" aria-label="Correlation matrix" tabIndex={0} className="overflow-auto">
      <table className="border-separate border-spacing-0.5 text-sm">
        <thead>
          <tr>
            <td />
            {chart.labels.map((label) => (
              <th key={label} scope="col" className="px-2 py-1 font-medium">
                {label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {chart.series.map((row) => (
            <tr key={row.name}>
              <th scope="row" className="px-2 py-1 text-left font-medium">
                {row.name}
              </th>
              {row.values.map((r, index) => (
                <td
                  key={chart.labels[index]}
                  style={{ background: shade(r) }}
                  className="rounded px-3 py-2 text-center tabular-nums"
                >
                  {r === null ? "n/a" : r.toFixed(2)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
