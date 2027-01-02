import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router";
import LiveRun, { useLiveRun } from "../agents/LiveRun";
import RunView, { statusText } from "../agents/RunView";
import Panel from "../components/visual/Panel";
import { DatasetPicker, SheetPicker } from "../datasets/DatasetPicker";
import GeminiNotice from "../documents/GeminiNotice";
import { useGeminiChoice } from "../hooks/useGeminiChoice";
import {
  askQuestion,
  getExecution,
  getSuggestions,
  listAgents,
  listExecutions,
} from "../services/agents";
import { errorMessage } from "../services/api";

function Problem({ error }: { error: unknown }) {
  return (
    <p role="alert" className="text-sm text-red-600 dark:text-red-400">
      {errorMessage(error)}
    </p>
  );
}

function Conversation({ datasetId }: { datasetId: string }) {
  const client = useQueryClient();
  // A link from the Agents page or the dashboard can point at a saved run.
  const [search] = useSearchParams();
  const [sheet, setSheet] = useState(() => Number(search.get("sheet")) || 0);
  const [question, setQuestion] = useState("");
  const [openId, setOpenId] = useState(() => search.get("run") ?? undefined);
  const live = useLiveRun();
  const gemini = useGeminiChoice();
  const agents = useQuery({ queryKey: ["agents"], queryFn: listAgents });
  const suggestions = useQuery({
    queryKey: ["datasets", datasetId, "suggestions", sheet],
    queryFn: () => getSuggestions(datasetId, sheet),
  });
  const history = useQuery({
    queryKey: ["executions", "list", datasetId],
    queryFn: () => listExecutions(datasetId),
  });
  const open = useQuery({
    queryKey: ["executions", openId],
    queryFn: () => getExecution(openId!),
    enabled: openId !== undefined,
    staleTime: Infinity, // a saved answer never changes
  });
  const ask = useMutation({
    mutationFn: (request: Parameters<typeof askQuestion>[0]) =>
      askQuestion(request, live.receive),
    onMutate: live.reset,
    // The run may have been saved even though the connection dropped.
    onError: () => client.invalidateQueries({ queryKey: ["executions", "list", datasetId] }),
    onSuccess: async (run) => {
      client.setQueryData(["executions", run.id], run);
      setOpenId(run.id);
      await client.invalidateQueries({ queryKey: ["executions", "list", datasetId] });
    },
  });

  const send = (text: string) => {
    setQuestion(text);
    setOpenId(undefined); // never leave the previous answer under a new question
    ask.mutate({ dataset_id: datasetId, sheet, question: text, use_gemini: gemini.use });
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    send(question.trim());
  };

  return (
    <div className="grid min-w-0 gap-3">
      <SheetPicker
        datasetId={datasetId}
        sheet={sheet}
        onSelect={(next) => {
          setSheet(next);
          setOpenId(undefined);
          ask.reset();
        }}
      />

      <Panel title="Your question">
        <form onSubmit={submit} className="flex flex-wrap gap-2">
          <input
            aria-label="Question"
            value={question}
            maxLength={500}
            onChange={(event) => setQuestion(event.target.value)}
            placeholder="For example: why did revenue change?"
            className="min-w-0 flex-1 basis-60 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-indigo-400/30 dark:bg-[#0b1440]"
          />
          <button
            type="submit"
            disabled={ask.isPending || question.trim().length < 3}
            className="rounded-md bg-blue-600 px-4 py-2 text-sm text-white disabled:opacity-50"
          >
            {ask.isPending ? "Working…" : "Ask"}
          </button>
        </form>
        <div role="group" aria-label="Example questions" className="mt-3 flex flex-wrap gap-2">
          {suggestions.data?.map((text) => (
            <button
              key={text}
              type="button"
              disabled={ask.isPending}
              onClick={() => send(text)}
              className="rounded-full border border-slate-300 px-3 py-1 text-xs dark:border-indigo-400/30"
            >
              {text}
            </button>
          ))}
        </div>
        {gemini.available && (
          <label className="mt-3 flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={gemini.use}
              onChange={(event) => gemini.choose(event.target.checked)}
            />
            Use Gemini ({gemini.model}) to read the question and summarise the results
          </label>
        )}
        {gemini.use ? (
          <GeminiNotice sends="your question, the column names, the computed results and passages from documents you shared (never the rows themselves)" />
        ) : (
          <p className="mt-3 text-xs text-slate-500">
            Rule-based mode: no AI model is used. Questions are matched on column names and words
            such as “why”, “top” and “trend”.
          </p>
        )}
      </Panel>

      {ask.isPending && <LiveRun run={live.run} agents={agents.data ?? []} />}
      {ask.isError && <Problem error={ask.error} />}
      {open.isError && <Problem error={open.error} />}
      {open.data && <RunView run={open.data} agents={agents.data ?? []} />}

      {history.data && history.data.total > 0 && (
        <Panel title="Earlier questions">
          <ul className="space-y-1 text-sm">
            {history.data.items.map((item) => (
              <li key={item.id}>
                <button
                  type="button"
                  aria-current={item.id === openId}
                  onClick={() => {
                    ask.reset();
                    setSheet(item.sheet);
                    setOpenId(item.id);
                  }}
                  className="w-full rounded-md px-2 py-1 text-left aria-[current=true]:bg-cyan-500/10"
                >
                  {item.question}
                  <span className="text-slate-500">
                    {" "}
                    · {statusText[item.status]} · {new Date(item.created_at).toLocaleString()}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </Panel>
      )}
    </div>
  );
}

export default function AskPage() {
  const { datasetId } = useParams();
  const navigate = useNavigate();
  return (
    <main data-mesh-anchor="0.3" className="mt-4 grid gap-3">
      <h1 className="text-lg font-semibold">Ask</h1>
      <DatasetPicker
        selected={datasetId}
        onSelect={(id) => navigate(id ? `/ask/${id}` : "/ask")}
      />
      {/* key: another dataset starts a clean page. */}
      {datasetId && <Conversation key={datasetId} datasetId={datasetId} />}
    </main>
  );
}
