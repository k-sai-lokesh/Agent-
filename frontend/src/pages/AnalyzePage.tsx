import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate, useParams } from "react-router";
import ResultView from "../analytics/ResultView";
import ToolForm from "../analytics/ToolForm";
import Panel from "../components/visual/Panel";
import { DatasetPicker, SheetPicker } from "../datasets/DatasetPicker";
import { listTools, runTool } from "../services/analytics";
import { errorMessage } from "../services/api";
import { getSchema } from "../services/datasets";
import type { Level, ToolInfo } from "../types/analytics";
import type { ColumnInfo } from "../types/datasets";

const questions: Record<Level, string> = {
  descriptive: "What happened?",
  diagnostic: "Why did it happen?",
  predictive: "What might happen next?",
  prescriptive: "What should we do?",
};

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
  const schema = useQuery({
    queryKey: ["datasets", datasetId, "schema", sheet],
    queryFn: () => getSchema(datasetId, sheet),
  });
  const tool = tools.find((t) => t.name === toolName);

  if (schema.isError) return <Problem error={schema.error} />;

  return (
    <div className="grid min-w-0 gap-3">
      <SheetPicker datasetId={datasetId} sheet={sheet} onSelect={setSheet} />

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
  const tools = useQuery({ queryKey: ["analytics", "tools"], queryFn: listTools });

  return (
    <main data-mesh-anchor="0.3" className="mt-4 grid gap-3">
      <h1 className="text-lg font-semibold">Analyze</h1>
      {tools.isError && <Problem error={tools.error} />}
      <DatasetPicker
        selected={datasetId}
        onSelect={(id) => navigate(id ? `/analyze/${id}` : "/analyze")}
      />
      {datasetId && tools.data && (
        // key: another dataset starts from its first sheet and first tool.
        <Workspace key={datasetId} datasetId={datasetId} tools={tools.data} />
      )}
    </main>
  );
}
