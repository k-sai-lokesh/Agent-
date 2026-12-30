import Panel from "../components/visual/Panel";
import { count } from "../datasets/format";
import type { ToolResult } from "../types/analytics";
import CorrelationMatrix from "./CorrelationMatrix";
import { formatCell } from "./format";
import ResultChart from "./ResultChart";

const cell = "border-b border-slate-200 px-2 py-1 dark:border-indigo-400/15";

export default function ResultView({ result }: { result: ToolResult }) {
  return (
    <Panel title={result.title} className="min-w-0">
      <ul className="list-disc space-y-1 pl-5 text-sm">
        {result.findings.map((finding, index) => (
          <li key={index}>{finding}</li>
        ))}
      </ul>

      {result.chart && (
        <div className="mt-4">
          {result.chart.type === "matrix" ? (
            <CorrelationMatrix chart={result.chart} />
          ) : (
            <ResultChart chart={result.chart} title={result.title} />
          )}
        </div>
      )}

      {result.table.rows.length > 0 && (
        <div
          role="region"
          aria-label="Result table"
          tabIndex={0}
          className="mt-4 max-h-96 overflow-auto"
        >
          <table className="w-full text-sm whitespace-nowrap">
            <thead>
              <tr>
                {result.table.columns.map((column, index) => (
                  <th
                    key={index}
                    scope="col"
                    className={`${cell} ${column.format === "text" ? "text-left" : "text-right"}`}
                  >
                    {column.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {result.table.rows.map((row, rowIndex) => (
                <tr key={rowIndex}>
                  {row.map((value, index) => {
                    const format = result.table.columns[index]?.format ?? "text";
                    return (
                      <td
                        key={index}
                        className={`${cell} ${format === "text" ? "text-left" : "text-right tabular-nums"}`}
                      >
                        {formatCell(value, format)}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {result.notes.length > 0 && (
        <div className="mt-3 rounded-md border border-amber-400/50 p-3 text-sm">
          <h3 className="font-medium">Keep in mind</h3>
          <ul className="mt-1 list-disc pl-5">
            {result.notes.map((note, index) => (
              <li key={index}>{note}</li>
            ))}
          </ul>
        </div>
      )}
      <p className="mt-2 text-xs text-slate-500">
        Used {count(result.rows_used)} of {count(result.rows_total)} rows.
      </p>
    </Panel>
  );
}
