import ResultView from "../analytics/ResultView";
import Panel from "../components/visual/Panel";
import MakeReport from "../reports/MakeReport";
import type { AgentInfo, Execution, RunStatus } from "../types/agents";
import AgentSteps from "./AgentSteps";

export const statusText: Record<RunStatus, string> = {
  completed: "Answered",
  partial: "Partly answered",
  failed: "Could not be answered",
  unclear: "Question not understood",
  not_available: "Not available",
};

function List({ title, items }: { title: string; items: string[] }) {
  if (!items.length) return null;
  return (
    <div className="mt-3 text-sm">
      <h3 className="font-medium">{title}</h3>
      <ul className="mt-1 list-disc pl-5">
        {items.map((item, index) => (
          <li key={index}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

export default function RunView({ run, agents }: { run: Execution; agents: AgentInfo[] }) {
  return (
    <>
      <Panel title="Answer">
        <p className="text-xs text-slate-500">
          {statusText[run.status]} · question read by{" "}
          {run.mode === "gemini" ? "Gemini" : "the built-in rules"} · “{run.question}”
        </p>
        <ul className="mt-2 space-y-1">
          {run.answer.map((line, index) => (
            <li key={index}>{line}</li>
          ))}
        </ul>
        <List title="Choices made for you" items={run.plan.assumptions} />
        <List title="Keep in mind" items={[...run.plan.notes, ...run.warnings]} />
        <MakeReport run={run} />
      </Panel>

      {run.narrative && (
        <Panel title="Summary written by Gemini">
          <p>{run.narrative}</p>
          <p className="mt-2 text-xs text-slate-500">
            Its figures were checked against the results. The wording was not, so rely on the
            answer above.
          </p>
        </Panel>
      )}

      <Panel title="How it was worked out">
        <AgentSteps steps={run.steps} agents={agents} />
      </Panel>

      {run.results.map((item, index) => (
        <ResultView key={index} result={item.result} />
      ))}
    </>
  );
}
