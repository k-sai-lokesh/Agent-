import { Link } from "react-router";
import ThemeToggle from "../components/ThemeToggle";
import AgentList from "../components/visual/AgentList";
import FlowChart from "../components/visual/FlowChart";
import Panel from "../components/visual/Panel";
import PulseGauge from "../components/visual/PulseGauge";
import { agents } from "../data/agents";

const levels = [
  { name: "Descriptive", question: "What happened?" },
  { name: "Diagnostic", question: "Why did it happen?" },
  { name: "Predictive", question: "What might happen next?" },
  { name: "Prescriptive", question: "What should we do?" },
];

const steps = ["Upload a CSV or Excel file", "Ask a question", "Agents analyse it", "Get a report"];

export default function LandingPage() {
  return (
    <div className="mx-auto max-w-6xl px-4 pb-10">
      <header className="flex items-center justify-between gap-3 py-4">
        <span className="text-xl font-semibold text-blue-700 dark:text-cyan-400">AgentIQ</span>
        <nav className="flex items-center gap-3 text-sm">
          <ThemeToggle />
          <Link to="/login">Sign in</Link>
          <Link to="/register" className="rounded-md bg-blue-600 px-3 py-1.5 text-white">
            Get started
          </Link>
        </nav>
      </header>

      <main>
        <h1 className="mt-6 text-center text-3xl font-semibold sm:text-4xl">
          Think Beyond Data. Decide with Intelligence.
        </h1>
        <p className="mx-auto mt-3 max-w-2xl text-center text-slate-600 dark:text-slate-300">
          A multi-agent data analysis engine, now being built. Upload, quality checks, analysis
          and questions work today; prediction comes next.
        </p>

        <div className="mt-8 grid gap-3 lg:grid-cols-[14rem_1fr_14rem]">
          <Panel title="The agents">
            <AgentList />
          </Panel>
          {/* A clear window: the background mesh rests here. */}
          <div
            data-mesh-anchor="1"
            data-mesh-size="1.12"
            className="min-h-80 rounded-xl border border-slate-200 dark:border-indigo-400/20"
          />
          <div className="grid gap-3">
            <Panel title="Trend preview">
              <FlowChart color="violet" seed={1} />
            </Panel>
            <Panel title="Forecast preview">
              <FlowChart color="cyan" seed={3} />
            </Panel>
          </div>
        </div>

        <div className="mt-3 grid gap-3 md:grid-cols-3">
          <Panel title="Share preview">
            <PulseGauge label="Decorative gauge" />
          </Panel>
          <Panel title="Signal preview" className="md:col-span-2">
            <FlowChart color="blue" seed={5} />
          </Panel>
        </div>
        <p className="mt-2 text-center text-xs text-slate-500">
          The moving charts above are decoration, not real data.
        </p>

        <h2 className="mt-12 text-xl font-semibold">Four levels of analytics</h2>
        <ul className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {levels.map((level) => (
            <li key={level.name}>
              <Panel title={level.name}>
                <p className="text-sm text-slate-600 dark:text-slate-300">{level.question}</p>
              </Panel>
            </li>
          ))}
        </ul>

        <h2 className="mt-12 text-xl font-semibold">Ten agents, including one supervisor</h2>
        <ul className="mt-3 grid gap-x-8 gap-y-2 text-sm sm:grid-cols-2">
          {agents.map((agent) => (
            <li key={agent.name}>
              <strong className="font-medium">{agent.name}:</strong> {agent.task}
            </li>
          ))}
        </ul>

        <h2 className="mt-12 text-xl font-semibold">How it will work</h2>
        <ol className="mt-3 grid gap-3 sm:grid-cols-4">
          {steps.map((step, index) => (
            <li key={step} className="text-sm">
              <span className="mr-2 text-cyan-600 dark:text-cyan-400">{index + 1}.</span>
              {step}
            </li>
          ))}
        </ol>
      </main>

      <footer className="mt-12 border-t border-slate-200 pt-4 text-sm text-slate-500 dark:border-indigo-400/20">
        AgentIQ, an academic and portfolio project.
      </footer>
    </div>
  );
}
