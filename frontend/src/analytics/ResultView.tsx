import Panel from "../components/visual/Panel";
import { count } from "../datasets/format";
import type { Table, ToolResult } from "../types/analytics";
import CorrelationMatrix from "./CorrelationMatrix";
import { formatCell } from "./format";
import ResultChart from "./ResultChart";

const cell = "border-b border-slate-200 px-2 py-1 dark:border-indigo-400/15";

function DataTable({ table, label }: { table: Table; label: string }) {
  return (
    <div role="region" aria-label={label} tabIndex={0} className="mt-3 max-h-96 overflow-auto">
      <table className="w-full text-sm whitespace-nowrap">
        <thead>
          <tr>
            {table.columns.map((column, index) => (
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
          {table.rows.map((row, rowIndex) => (
            <tr key={rowIndex}>
              {row.map((value, index) => {
                const format = table.columns[index]?.format ?? "text";
                return (
                  <td
                    key={index}
                    className={`${cell} ${format === "text" ? "text-left" : "text-right tabular-nums"} ${
                      // A document passage has to wrap, or the table would be one line wide.
                      typeof value === "string" && value.length > 80
                        ? "min-w-80 align-top whitespace-normal"
                        : ""
                    }`}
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
  );
}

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

      {result.table.rows.length > 0 && <DataTable table={result.table} label="Result table" />}

      {result.sections?.map((section) => (
        <div key={section.title} className="mt-5">
          <h3 className="text-sm font-medium">{section.title}</h3>
          {section.chart && (
            <div className="mt-2">
              <ResultChart chart={section.chart} title={section.title} />
            </div>
          )}
          {section.table && <DataTable table={section.table} label={section.title} />}
        </div>
      ))}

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
        Used {count(result.rows_used)} of {count(result.rows_total)}{" "}
        {result.level === "research" ? "passages" : "rows"}.
      </p>
    </Panel>
  );
}
