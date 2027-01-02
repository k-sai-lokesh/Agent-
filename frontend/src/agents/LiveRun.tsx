import { useCallback, useState } from "react";
import Panel from "../components/visual/Panel";
import type { AgentInfo, Progress, Step } from "../types/agents";
import AgentSteps from "./AgentSteps";

interface Running {
  steps: Step[];
  working: string[]; // agents that started and have not reported yet
}

const idle: Running = { steps: [], working: [] };

function advance(run: Running, progress: Progress): Running {
  if (progress.type === "working") {
    return { ...run, working: [...run.working, progress.agent] };
  }
  const done = run.working.indexOf(progress.step.agent);
  return {
    steps: [...run.steps, progress.step],
    working: run.working.filter((_, index) => index !== done),
  };
}

export function useLiveRun() {
  const [run, setRun] = useState(idle);
  const receive = useCallback(
    (progress: Progress) => setRun((current) => advance(current, progress)),
    [],
  );
  const reset = useCallback(() => setRun(idle), []);
  return { run, receive, reset };
}

/** The agents at work, as the server reports them. */
export default function LiveRun({ run, agents }: { run: Running; agents: AgentInfo[] }) {
  const title = (name: string) => agents.find((a) => a.name === name)?.title ?? name;
  return (
    <Panel title="Agents at work">
      <AgentSteps steps={run.steps} agents={agents} />
      <ul role="status" className="mt-3 space-y-1 text-sm">
        {run.working.length === 0 && run.steps.length === 0 && <li>Starting…</li>}
        {run.working.map((name, index) => (
          <li key={index} className="flex items-center gap-3">
            <span
              aria-hidden="true"
              className="anim-dot size-2.5 shrink-0 rounded-full bg-current text-cyan-400"
            />
            {title(name)} is working…
          </li>
        ))}
      </ul>
    </Panel>
  );
}
