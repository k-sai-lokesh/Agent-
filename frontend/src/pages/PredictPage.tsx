import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate, useParams } from "react-router";
import ResultView from "../analytics/ResultView";
import type { Values } from "../analytics/params";
import ToolForm from "../analytics/ToolForm";
import Panel from "../components/visual/Panel";
import { DatasetPicker, SheetPicker } from "../datasets/DatasetPicker";
import { listTools, runTool } from "../services/analytics";
import { errorMessage } from "../services/api";
import { getSchema } from "../services/datasets";
import {
  getModel,
  listModels,
  listTargets,
  makeForecast,
  trainModel,
} from "../services/predictions";
import type { ToolInfo } from "../types/analytics";
import type { ColumnInfo } from "../types/datasets";

const tasks = [
  { tool: "predict", label: "Predict", action: "Train and compare models" },
  { tool: "forecast", label: "Forecast", action: "Forecast" },
  { tool: "what_if", label: "What if", action: "Run what-if" },
  { tool: "recommend", label: "Recommend", action: "Get recommendations" },
] as const;
type TaskName = (typeof tasks)[number]["tool"];

const chip =
  "rounded-md border border-slate-300 px-3 py-1 text-sm aria-pressed:border-cyan-500 aria-pressed:bg-cyan-500/10 dark:border-indigo-400/30";

function Problem({ error }: { error: unknown }) {
  return (
    <p role="alert" className="text-sm text-red-600 dark:text-red-400">
      {errorMessage(error)}
    </p>
  );
}

/** One task on one sheet. It is remounted when either changes, so no old result stays up. */
function Runner({
  datasetId,
  sheet,
  tool,
  action,
  columns,
}: {
  datasetId: string;
  sheet: number;
  tool: ToolInfo;
  action: string;
  columns: ColumnInfo[];
}) {
  const client = useQueryClient();
  const usesTarget = tool.name !== "forecast";
  const targets = useQuery({
    queryKey: ["predictions", "targets", datasetId, sheet],
    queryFn: () => listTargets(datasetId, sheet),
  });
  const [picked, setPicked] = useState<string>();
  // What-ifs and recommendations work on a number or a yes/no outcome only.
  const options = (targets.data ?? []).filter(
    (option) => tool.name === "predict" || option.task === "regression" || option.yes_no,
  );
  const target = picked ?? options[0]?.column;
  // A forecast starts with the number most worth predicting, not just the first column.
  const measure = targets.data?.find((option) => option.task === "regression")?.column;
  const initial: Values = {};
  if (usesTarget && target) initial.target = target;
  if (!usesTarget && measure) initial.measure = measure;

  // Predictions and forecasts are saved; what-ifs and recommendations are only shown.
  const run = useMutation({
    mutationFn: async (params: Record<string, unknown>) => {
      const request = { dataset_id: datasetId, sheet, params };
      if (tool.name === "predict") return (await trainModel(request)).result;
      if (tool.name === "forecast") return (await makeForecast(request)).result;
      return runTool({ ...request, tool: tool.name });
    },
    onSuccess: () => client.invalidateQueries({ queryKey: ["predictions", "models"] }),
  });

  return (
    <>
      <Panel title={tool.title}>
        <p className="mb-3 text-sm text-slate-500">{tool.description}</p>
        {usesTarget && targets.isError && <Problem error={targets.error} />}
        {usesTarget && targets.data && (
          <div className="mb-4">
            <p className="text-xs text-slate-500">
              {options.length
                ? "Columns that can be predicted"
                : "No column here has enough data to predict."}
            </p>
            <div className="mt-1 flex flex-wrap gap-2">
              {options.slice(0, 8).map((option) => (
                <button
                  key={option.column}
                  type="button"
                  aria-pressed={option.column === target}
                  onClick={() => {
                    setPicked(option.column);
                    run.reset();
                  }}
                  className={chip}
                >
                  {option.column}
                </button>
              ))}
            </div>
            <p className="mt-2 text-sm">
              {options.find((option) => option.column === target)?.reason}
            </p>
          </div>
        )}
        {!targets.isPending && (
          <ToolForm
            key={(usesTarget ? target : measure) ?? ""}
            tool={tool}
            columns={columns}
            initial={initial}
            action={action}
            busy={run.isPending}
            onRun={(params) => run.mutate(params)}
          />
        )}
        {run.isPending && (
          <p role="status" className="mt-2 text-sm">
            Working on it. Comparing models can take up to a minute on a large file.
          </p>
        )}
      </Panel>
      {run.isError && <Problem error={run.error} />}
      {run.data && <ResultView result={run.data} />}
    </>
  );
}

function SavedModels({ datasetId }: { datasetId: string }) {
  const [open, setOpen] = useState<string>();
  const list = useQuery({
    queryKey: ["predictions", "models", datasetId],
    queryFn: () => listModels(datasetId),
  });
  const model = useQuery({
    queryKey: ["predictions", "model", open],
    queryFn: () => getModel(open!),
    enabled: open !== undefined,
  });

  return (
    <>
      <Panel title="Saved models and forecasts">
        {list.isError && <Problem error={list.error} />}
        {list.data?.total === 0 && (
          <p className="text-sm">Nothing saved for this dataset yet.</p>
        )}
        <ul className="space-y-1">
          {list.data?.items.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                aria-pressed={item.id === open}
                onClick={() => setOpen(item.id === open ? undefined : item.id)}
                className={`${chip} w-full text-left`}
              >
                {item.kind === "predict" ? "Prediction" : "Forecast"} of {item.target} ·{" "}
                {item.algorithm} · {new Date(item.created_at).toLocaleString()}
              </button>
            </li>
          ))}
        </ul>
        {list.data && list.data.total > list.data.items.length && (
          <p className="mt-2 text-xs text-slate-500">
            Showing the newest {list.data.items.length} of {list.data.total}.
          </p>
        )}
      </Panel>
      {model.isError && <Problem error={model.error} />}
      {open && model.data && <ResultView result={model.data.result} />}
    </>
  );
}

function Workspace({ datasetId, tools }: { datasetId: string; tools: ToolInfo[] }) {
  const [sheet, setSheet] = useState(0);
  const [name, setName] = useState<TaskName>("predict");
  const schema = useQuery({
    queryKey: ["datasets", datasetId, "schema", sheet],
    queryFn: () => getSchema(datasetId, sheet),
  });
  const task = tasks.find((t) => t.tool === name)!;
  const tool = tools.find((t) => t.name === name);

  if (schema.isError) return <Problem error={schema.error} />;

  return (
    <div className="grid min-w-0 gap-3">
      <SheetPicker datasetId={datasetId} sheet={sheet} onSelect={setSheet} />
      <div role="group" aria-label="Task" className="flex flex-wrap gap-2">
        {tasks.map((t) => (
          <button
            key={t.tool}
            type="button"
            aria-pressed={t.tool === name}
            onClick={() => setName(t.tool)}
            className={chip}
          >
            {t.label}
          </button>
        ))}
      </div>
      {schema.isPending && <p className="text-sm">Loading…</p>}
      {schema.data && tool && (
        <Runner
          key={`${sheet}-${name}`}
          datasetId={datasetId}
          sheet={sheet}
          tool={tool}
          action={task.action}
          columns={schema.data.columns}
        />
      )}
      <SavedModels datasetId={datasetId} />
    </div>
  );
}

export default function PredictPage() {
  const { datasetId } = useParams();
  const navigate = useNavigate();
  const tools = useQuery({ queryKey: ["analytics", "tools"], queryFn: listTools });

  return (
    <main data-mesh-anchor="0.7" className="mt-4 grid gap-3">
      <h1 className="text-lg font-semibold">Predict</h1>
      {tools.isError && <Problem error={tools.error} />}
      <DatasetPicker
        selected={datasetId}
        onSelect={(id) => navigate(id ? `/predict/${id}` : "/predict")}
      />
      {datasetId && tools.data && (
        <Workspace key={datasetId} datasetId={datasetId} tools={tools.data} />
      )}
    </main>
  );
}
