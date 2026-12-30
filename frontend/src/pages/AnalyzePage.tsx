import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import ResultView from "../analytics/ResultView";
import ToolForm from "../analytics/ToolForm";
import Panel from "../components/visual/Panel";
import { listTools, runTool } from "../services/analytics";
import { errorMessage } from "../services/api";
import { getDataset, getSchema, listDatasets } from "../services/datasets";
import type { Level, ToolInfo } from "../types/analytics";
import type { ColumnInfo } from "../types/datasets";

const select =
  "rounded-md border border-slate-300 bg-white px-2 py-1 text-sm dark:border-indigo-400/30 dark:bg-[#0b1440]";
const questions: Record<Level, string> = {
  descriptive: "What happened?",
  diagnostic: "Why did it happen?",
};
const NEWEST = 50;

function Problem({ error }: { error: unknown }) {
  return (
    <p role="alert" className="text-sm text-red-600 dark:text-red-400">
      {errorMessage(error)}
    </p>
  );
}

/** One tool on one sheet. It is remounted when either changes, so no old result stays up. */
function Runner({
  datasetId,
  sheet,
  tool,
  columns,
}: {
  datasetId: string;
  sheet: number;
  tool: ToolInfo;
  columns: ColumnInfo[];
}) {
  const run = useMutation({ mutationFn: runTool });
  return (
    <>
      <Panel title={tool.title}>
        <p className="mb-3 text-sm text-slate-500">{tool.description}</p>
        <ToolForm
          tool={tool}
          columns={columns}
          busy={run.isPending}
          onRun={(params) => run.mutate({ dataset_id: datasetId, sheet, tool: tool.name, params })}
        />
      </Panel>
      {run.isError && <Problem error={run.error} />}
      {run.data && <ResultView result={run.data} />}
    </>
  );
}

function Workspace({ datasetId, tools }: { datasetId: string; tools: ToolInfo[] }) {
  const [sheet, setSheet] = useState(0);
  const [toolName, setToolName] = useState(tools[0]?.name ?? "");
  const detail = useQuery({
    queryKey: ["datasets", datasetId, "detail"],
    queryFn: () => getDataset(datasetId),
  });
  const schema = useQuery({
    queryKey: ["datasets", datasetId, "schema", sheet],
    queryFn: () => getSchema(datasetId, sheet),
  });
  const tool = tools.find((t) => t.name === toolName);

  if (detail.isError) return <Problem error={detail.error} />;
  if (schema.isError) return <Problem error={schema.error} />;

  return (
    <div className="grid min-w-0 gap-3">
      {detail.data && detail.data.sheets.length > 1 && (
        <label className="flex items-center gap-2 text-sm">
          Worksheet
          <select
            className={select}
            value={sheet}
            onChange={(event) => setSheet(Number(event.target.value))}
          >
            {detail.data.sheets.map((s) => (
              <option key={s.position} value={s.position}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
      )}

      <div className="grid gap-3 sm:grid-cols-2">
        {(Object.keys(questions) as Level[]).map((level) => (
          <Panel key={level} title={questions[level]}>
            <div className="flex flex-wrap gap-2">
              {tools
                .filter((t) => t.level === level)
                .map((t) => (
                  <button
                    key={t.name}
                    type="button"
                    aria-pressed={t.name === toolName}
                    onClick={() => setToolName(t.name)}
                    className="rounded-md border border-slate-300 px-3 py-1 text-sm aria-pressed:border-cyan-500 aria-pressed:bg-cyan-500/10 dark:border-indigo-400/30"
                  >
                    {t.title}
                  </button>
                ))}
            </div>
          </Panel>
        ))}
      </div>

      {schema.isPending && <p className="text-sm">Loading…</p>}
      {schema.data && tool && (
        <Runner
          key={`${sheet}-${tool.name}`}
          datasetId={datasetId}
          sheet={sheet}
          tool={tool}
          columns={schema.data.columns}
        />
      )}
    </div>
  );
}

export default function AnalyzePage() {
  const { datasetId } = useParams();
  const navigate = useNavigate();
  const list = useQuery({
    queryKey: ["datasets", "list", { search: "", fileType: "", page: 1, pageSize: NEWEST }],
    queryFn: () => listDatasets({ search: "", fileType: "", page: 1, pageSize: NEWEST }),
  });
  const tools = useQuery({ queryKey: ["analytics", "tools"], queryFn: listTools });
  // A dataset older than the newest ones can still be opened from the Datasets page.
  const current = useQuery({
    queryKey: ["datasets", datasetId, "detail"],
    queryFn: () => getDataset(datasetId!),
    enabled: datasetId !== undefined,
  });
  const options = [...(list.data?.items ?? [])];
  if (current.data && !options.some((d) => d.id === current.data.id)) options.push(current.data);

  return (
    <main data-mesh-anchor="0.3" className="mt-4 grid gap-3">
      <h1 className="text-lg font-semibold">Analyze</h1>
      {list.isError && <Problem error={list.error} />}
      {tools.isError && <Problem error={tools.error} />}
      {list.data?.total === 0 ? (
        <p className="text-sm">
          You have no datasets yet.{" "}
          <Link to="/datasets" className="text-blue-600 underline dark:text-cyan-400">
            Upload one first.
          </Link>
        </p>
      ) : (
        <label className="flex flex-wrap items-center gap-2 text-sm">
          Dataset
          <select
            className={`${select} max-w-full min-w-0`}
            value={datasetId ?? ""}
            onChange={(event) =>
              navigate(event.target.value ? `/analyze/${event.target.value}` : "/analyze")
            }
          >
            <option value="">Choose a dataset</option>
            {options.map((dataset) => (
              <option key={dataset.id} value={dataset.id}>
                {dataset.name}
              </option>
            ))}
          </select>
        </label>
      )}
      {list.data && list.data.total > NEWEST && (
        <p className="text-xs text-slate-500">
          The list shows your {NEWEST} newest. Open an older one from the Datasets page.
        </p>
      )}
      {datasetId && tools.data && (
        // key: another dataset starts from its first sheet and first tool.
        <Workspace key={datasetId} datasetId={datasetId} tools={tools.data} />
      )}
    </main>
  );
}
