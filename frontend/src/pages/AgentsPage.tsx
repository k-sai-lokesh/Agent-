import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import Panel from "../components/visual/Panel";
import { getAgentStatus } from "../services/agents";
import { errorMessage } from "../services/api";
import type { AgentStatus } from "../types/agents";

function Agent({ agent }: { agent: AgentStatus }) {
  const ran = agent.completed + agent.failed;
  return (
    <Panel title={agent.title} className="min-w-0">
      <p className="text-sm">{agent.description}</p>
      <p className="mt-1 text-xs text-slate-500">
        {agent.available ? "Ready" : `Not built yet (Phase ${agent.phase})`}
      </p>
      <dl className="mt-3 grid grid-cols-4 gap-2 text-sm">
        {[
          ["Done", agent.completed],
          ["Failed", agent.failed],
          ["Skipped", agent.skipped],
          ["Average", agent.average_ms === null ? "–" : `${agent.average_ms} ms`],
        ].map(([label, value]) => (
          <div key={label}>
            <dt className="text-xs text-slate-500">{label}</dt>
            <dd className="font-semibold">{value}</dd>
          </div>
        ))}
      </dl>
      {agent.recent.length === 0 ? (
        <p className="mt-3 text-xs text-slate-500">
          {ran + agent.skipped === 0 ? "No work recorded yet." : ""}
        </p>
      ) : (
        <ul aria-label={`Recent work by ${agent.title}`} className="mt-3 space-y-2 text-sm">
          {agent.recent.map((step, index) => (
            <li key={index} className="border-t border-slate-200 pt-2 dark:border-indigo-400/20">
              <p className="font-medium">{step.task}</p>
              <p className={`break-words ${step.error ? "text-red-600 dark:text-red-400" : ""}`}>
                {step.error ?? step.summary}
              </p>
              <p className="text-xs text-slate-500">
                {step.status} · {new Date(step.started_at).toLocaleString()}
                {step.status !== "skipped" && ` · ${step.duration_ms} ms`}
                {step.attempts > 1 && ` · ${step.attempts} attempts`} ·{" "}
                <Link
                  to={`/ask/${step.dataset_id}?run=${step.request_id}&sheet=${step.sheet}`}
                  className="underline"
                >
                  “{step.question}”
                </Link>
              </p>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

export default function AgentsPage() {
  const status = useQuery({ queryKey: ["agents", "status"], queryFn: getAgentStatus });
  return (
    <main data-mesh-anchor="0.3" className="mt-4 grid gap-3">
      <h1 className="text-lg font-semibold">Agents</h1>
      <p className="text-sm text-slate-600 dark:text-slate-300">
        What each agent has done for your questions on the Ask page. To watch them work, ask a
        question there.
      </p>
      {status.isPending && <p className="text-sm">Loading…</p>}
      {status.isError && (
        <p role="alert" className="text-sm text-red-600 dark:text-red-400">
          {errorMessage(status.error)}
        </p>
      )}
      <div className="grid gap-3 md:grid-cols-2">
        {status.data?.map((agent) => <Agent key={agent.name} agent={agent} />)}
      </div>
    </main>
  );
}
