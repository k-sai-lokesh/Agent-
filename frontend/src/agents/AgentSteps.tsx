import type { AgentInfo, Step } from "../types/agents";

const colour = {
  completed: "bg-emerald-500",
  failed: "bg-red-500",
  skipped: "bg-slate-400",
};

/** What each agent did, in the order it did it. */
export default function AgentSteps({ steps, agents }: { steps: Step[]; agents: AgentInfo[] }) {
  const title = (name: string) => agents.find((a) => a.name === name)?.title ?? name;
  return (
    <ol aria-label="Agent steps" className="space-y-3">
      {steps.map((step, index) => (
        <li key={index} className="flex gap-3 text-sm">
          <span
            aria-hidden="true"
            className={`mt-1.5 size-2.5 shrink-0 rounded-full ${colour[step.status]}`}
          />
          <div className="min-w-0">
            <p>
              <span className="font-medium">{title(step.agent)}</span>
              <span className="text-slate-500"> · {step.task}</span>
            </p>
            <p className="break-words">{step.error ?? step.summary}</p>
            <p className="text-xs text-slate-500">
              {step.status}
              {step.status !== "skipped" && ` in ${step.duration_ms} ms`}
              {step.attempts > 1 && `, after ${step.attempts} attempts`}
            </p>
          </div>
        </li>
      ))}
    </ol>
  );
}
