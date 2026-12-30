import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import Panel from "../components/visual/Panel";
import { errorMessage } from "../services/api";
import {
  deleteDataset,
  getDataset,
  getPreview,
  getQuality,
  getSchema,
} from "../services/datasets";
import { bytes, count } from "./format";
import QualityPanel from "./QualityPanel";
import { summarise } from "./summarise";

const cell = "border-b border-slate-200 px-2 py-1 text-left dark:border-indigo-400/15";

function Problem({ error }: { error: unknown }) {
  return (
    <p role="alert" className="text-sm text-red-600 dark:text-red-400">
      {errorMessage(error)}
    </p>
  );
}

export default function DatasetView({ id, onDeleted }: { id: string; onDeleted: () => void }) {
  const client = useQueryClient();
  const [sheet, setSheet] = useState(0);
  const [confirming, setConfirming] = useState(false);
  const detail = useQuery({ queryKey: ["datasets", id, "detail"], queryFn: () => getDataset(id) });
  const schema = useQuery({
    queryKey: ["datasets", id, "schema", sheet],
    queryFn: () => getSchema(id, sheet),
  });
  const preview = useQuery({
    queryKey: ["datasets", id, "preview", sheet],
    queryFn: () => getPreview(id, sheet),
  });
  const quality = useQuery({
    queryKey: ["datasets", id, "quality"],
    queryFn: () => getQuality(id),
  });
  const remove = useMutation({
    mutationFn: () => deleteDataset(id),
    onSuccess: async () => {
      onDeleted();
      client.removeQueries({ queryKey: ["datasets", id] });
      await client.invalidateQueries({ queryKey: ["datasets", "list"] });
    },
  });

  if (detail.isPending) return <p className="p-4 text-sm">Loading…</p>;
  if (detail.isError) return <Problem error={detail.error} />;
  const data = detail.data;
  const info = data.sheets[sheet] ?? data.sheets[0]!;
  const checked = quality.data?.sheets[sheet];
  const facts = [
    ["Rows", count(info.row_count)],
    ["Columns", count(info.column_count)],
    ["Duplicate rows", count(info.duplicate_row_count)],
    ["In memory", bytes(info.memory_bytes)],
    ["File size", bytes(data.size_bytes)],
  ];

  return (
    <div className="grid min-w-0 gap-3">
      <Panel title="Dataset">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <h2 className="min-w-0 text-lg font-semibold break-all">{data.name}</h2>
          <div className="flex gap-2">
            <Link to={`/ask/${id}`} className="rounded-md bg-blue-600 px-3 py-1 text-sm text-white">
              Ask
            </Link>
            <Link to={`/analyze/${id}`} className="rounded-md bg-blue-600 px-3 py-1 text-sm text-white">
              Analyze
            </Link>
            <button
              type="button"
              onClick={() => setConfirming(true)}
              className="rounded-md border border-red-400/60 px-3 py-1 text-sm text-red-600 dark:text-red-400"
            >
              Delete
            </button>
          </div>
        </div>
        {confirming && (
          <div
            role="alertdialog"
            aria-label="Confirm deletion"
            className="mt-3 rounded-md border border-red-400/60 p-3 text-sm"
          >
            <p>Delete “{data.name}”, its file and its question history? This cannot be undone.</p>
            <div className="mt-2 flex gap-2">
              <button
                type="button"
                onClick={() => remove.mutate()}
                disabled={remove.isPending}
                className="rounded-md bg-red-600 px-3 py-1 text-white"
              >
                Delete for good
              </button>
              <button type="button" autoFocus onClick={() => setConfirming(false)}>
                Keep it
              </button>
            </div>
          </div>
        )}
        {remove.isError && <Problem error={remove.error} />}

        {data.sheets.length > 1 && (
          <div role="group" aria-label="Worksheets" className="mt-3 flex flex-wrap gap-2">
            {data.sheets.map((s) => (
              <button
                key={s.position}
                type="button"
                aria-pressed={s.position === sheet}
                onClick={() => setSheet(s.position)}
                className="rounded-md border border-slate-300 px-3 py-1 text-sm aria-pressed:border-cyan-500 aria-pressed:bg-cyan-500/10 dark:border-indigo-400/30"
              >
                {s.name}
              </button>
            ))}
          </div>
        )}

        <dl className="mt-3 flex flex-wrap gap-x-8 gap-y-2">
          {facts.map(([label, value]) => (
            <div key={label}>
              <dt className="text-xs text-slate-500">{label}</dt>
              <dd className="text-lg font-medium">{value}</dd>
            </div>
          ))}
        </dl>
        {info.warnings.length > 0 && (
          <div className="mt-3 rounded-md border border-amber-400/50 p-3 text-sm">
            <h3 className="font-medium">How the file was read</h3>
            <ul className="mt-1 list-disc pl-5">
              {info.warnings.map((warning, index) => (
                <li key={index}>{warning}</li>
              ))}
            </ul>
          </div>
        )}
      </Panel>

      {quality.isError && <Problem error={quality.error} />}
      {quality.data !== undefined && <QualityPanel id={id} sheet={sheet} report={quality.data} />}

      <Panel title="Columns" className="min-w-0">
        {schema.isPending && <p className="text-sm">Loading…</p>}
        {schema.isError && <Problem error={schema.error} />}
        {schema.data && (
          <div
            role="region"
            aria-label="Column details"
            tabIndex={0}
            className="max-h-80 overflow-auto"
          >
            <table className="w-full text-sm">
              <thead>
                <tr>
                  {[
                    "Column",
                    "Type",
                    "Missing",
                    "Distinct values",
                    ...(checked ? ["Quality", "Contents"] : []),
                  ].map((title) => (
                    <th key={title} scope="col" className={cell}>
                      {title}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {schema.data.columns.map((column) => (
                  <tr key={column.position}>
                    <th scope="row" className={`${cell} font-medium`}>
                      {column.name}
                    </th>
                    <td className={cell}>{column.kind}</td>
                    <td className={cell}>{count(column.missing_count)}</td>
                    <td className={cell}>{count(column.unique_count)}</td>
                    {checked?.columns[column.position] && (
                      <>
                        <td className={cell}>{checked.columns[column.position]!.score}</td>
                        <td className={cell}>{summarise(checked.columns[column.position]!)}</td>
                      </>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      <Panel title="Preview" className="min-w-0">
        {preview.isPending && <p className="text-sm">Loading…</p>}
        {preview.isError && <Problem error={preview.error} />}
        {preview.data && (
          <>
            <div
              role="region"
              aria-label="Data preview"
              tabIndex={0}
              className="max-h-96 overflow-auto"
            >
              <table className="w-full text-sm whitespace-nowrap">
                <thead>
                  <tr>
                    {preview.data.columns.map((name) => (
                      <th key={name} scope="col" className={cell}>
                        {name}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {preview.data.rows.map((row, rowIndex) => (
                    <tr key={rowIndex}>
                      {row.map((value, columnIndex) => (
                        <td key={columnIndex} className={cell}>
                          {value === null ? (
                            <span className="text-slate-400">missing</span>
                          ) : (
                            String(value)
                          )}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-2 text-xs text-slate-500">
              First {count(preview.data.rows.length)} of {count(preview.data.total_rows)} rows.
            </p>
          </>
        )}
      </Panel>
    </div>
  );
}
