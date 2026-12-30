import { agents as planned } from "../../data/agents";

// bg-current plus a text colour, so each dot glows in its own colour.
const dots = ["text-cyan-400", "text-blue-500", "text-violet-500", "text-fuchsia-500", "text-indigo-400"];

/** Status dots pulse in a wave from top to bottom, with a passing row glimmer. */
export default function AgentList({
  agents = planned,
}: {
  /** With a status, as the server reports it; without one on the public landing page. */
  agents?: readonly { name: string; status?: string }[];
}) {
  return (
    <ul className="space-y-1">
      {agents.map((agent, index) => (
        <li
          key={agent.name}
          className="anim-glimmer flex items-center gap-3 rounded-md px-2 py-1.5 text-sm"
          style={{ animationDelay: `${index * 0.3}s` }}
        >
          <span
            aria-hidden="true"
            className={`anim-dot size-2.5 shrink-0 rounded-full bg-current ${dots[index % dots.length]}`}
            style={{ animationDelay: `${index * 0.3}s` }}
          />
          <span className="flex-1">{agent.name}</span>
          {agent.status && (
            <span className="text-xs text-slate-500 dark:text-slate-400">{agent.status}</span>
          )}
        </li>
      ))}
    </ul>
  );
}
