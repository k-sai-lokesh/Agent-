import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { statusText } from "../agents/RunView";
import SystemStatus from "../components/SystemStatus";
import AgentList from "../components/visual/AgentList";
import Panel from "../components/visual/Panel";
import PulseGauge from "../components/visual/PulseGauge";
import { useCurrentUser } from "../hooks/useAuth";
import { listAgents } from "../services/agents";
import { errorMessage } from "../services/api";
import { getDashboard } from "../services/dashboard";
import type { RunStatus } from "../types/agents";
import type { Activity, Dashboard } from "../types/dashboard";

const kindText = { upload: "Upload", question: "Question", model: "Training", document: "Document", report: "Report" };

function linkTo(item: Activity): string {
  if (item.kind === "question") {
    return `/ask/${item.dataset_id}?run=${item.run_id}&sheet=${item.sheet}`;
  }
  if (item.kind === "model") return `/predict/${item.dataset_id}`;
  if (item.kind === "upload") return `/datasets/${item.dataset_id}`;
  if (item.kind === "report") return `/reports/${item.report_id}`;
  return "/documents";
}

function detail(item: Activity): string {
  return item.kind === "question" ? statusText[item.detail as RunStatus] : item.detail;
}

const day = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short" });

function Usage({ usage }: { usage: Dashboard["usage"] }) {
  const most = Math.max(1, ...usage.map((d) => d.questions));
  const total = usage.reduce((sum, d) => sum + d.questions, 0);
  return (
    <>
      <p className="text-sm">
        {total} in the last {usage.length} days
      </p>
      <ol aria-label="Questions per day" className="mt-2 flex h-20 items-end gap-[2px]">
        {usage.map((d) => (
          <li
            key={d.date}
            title={`${day(d.date)}: ${d.questions}`}
            className="flex h-full flex-1 items-end border-b border-slate-300 dark:border-indigo-400/30"
          >
            <span
              aria-hidden="true"
              className="w-full rounded-t bg-[var(--chart-main)]"
              style={{ height: `${(100 * d.questions) / most}%` }}
            />
            <span className="sr-only">
              {day(d.date)}: {d.questions}
            </span>
          </li>
        ))}
      </ol>
      {usage.length > 0 && (
        <p className="mt-1 flex justify-between text-xs text-slate-500">
          <span>{day(usage[0]!.date)}</span>
          <span>Today</span>
        </p>
      )}
    </>
  );
}

function Figures({ data }: { data: Dashboard }) {
  const { totals, quality, activity, outcomes } = data;
  const tiles = [
    ["Datasets", totals.datasets],
    ["Rows of data", totals.rows],
    ["Questions asked", totals.questions],
    ["Models trained", totals.models],
    ["Documents", totals.documents],
    ["Reports", totals.reports],
  ] as const;
  return (
    <>
      <dl className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-6">
        {tiles.map(([label, value]) => (
          <div
            key={label}
            className="rounded-xl border border-slate-200 bg-white/65 p-3 dark:border-indigo-400/20 dark:bg-[#0b1440]/60"
          >
            <dt className="text-xs text-slate-500">{label}</dt>
            <dd className="text-2xl font-semibold">{value.toLocaleString()}</dd>
          </div>
        ))}
      </dl>

      <div className="grid gap-3 md:grid-cols-2">
        <Panel title="Data quality">
          {quality.average === null ? (
            <p className="text-sm">Upload a dataset to see its quality score.</p>
          ) : (
            <>
              <p className="text-sm">
                <span className="text-2xl font-semibold">{quality.average}</span> average out of
                100, over {quality.checked} dataset(s)
              </p>
              <h3 className="mt-2 text-xs text-slate-500">Lowest first</h3>
              <ul className="mt-1 space-y-1 text-sm">
                {quality.lowest.map((item) => (
                  <li key={item.dataset_id} className="flex justify-between gap-3">
                    <Link to={`/datasets/${item.dataset_id}`} className="truncate underline">
                      {item.name}
                    </Link>
                    <span>{item.score}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
        </Panel>

        <Panel title="Questions per day">
          <Usage usage={data.usage} />
          {totals.questions > 0 && (
            <p className="mt-2 text-xs text-slate-500">
              All time:{" "}
              {Object.entries(outcomes)
                .map(([status, count]) => `${count} ${statusText[status as RunStatus].toLowerCase()}`)
                .join(" · ")}
            </p>
          )}
        </Panel>
      </div>

      <Panel title="Recent activity">
        {activity.length === 0 && <p className="text-sm">Nothing yet.</p>}
        <ul aria-label="Recent activity" className="space-y-1 text-sm">
          {activity.map((item, index) => (
            <li key={index} className="flex flex-wrap items-baseline gap-x-2">
              <span className="w-20 text-xs text-slate-500">{kindText[item.kind]}</span>
              <Link to={linkTo(item)} className="min-w-0 break-words underline">
                {item.title}
              </Link>
              <span className="text-xs text-slate-500">
                {detail(item) && `${detail(item)} · `}
                {new Date(item.at).toLocaleString()}
              </span>
            </li>
          ))}
        </ul>
      </Panel>
    </>
  );
}

export default function HomePage() {
  const { data: user } = useCurrentUser();
  const agents = useQuery({ queryKey: ["agents"], queryFn: listAgents });
  const dashboard = useQuery({ queryKey: ["dashboard"], queryFn: getDashboard });
  const ready = agents.data?.filter((a) => a.available).length ?? 0;
  const total = agents.data?.length ?? 0;
  const empty = dashboard.data?.totals.datasets === 0;
  const actions = [
    { to: "/datasets", label: empty ? "Upload your first dataset" : "Upload data" },
    { to: "/ask", label: "Ask a question" },
    { to: "/predict", label: "Predict" },
    { to: "/documents", label: "Add a document" },
  ];

  return (
    <main className="mt-4 grid gap-3 lg:grid-cols-[1fr_16rem]">
      <div data-mesh-anchor="0.6" className="grid min-w-0 content-start gap-3">
        <div>
          <h1 className="text-xl font-semibold">Welcome, {user?.full_name}</h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
            Signed in as {user?.email}
          </p>
          <nav aria-label="Quick actions" className="mt-3 flex flex-wrap gap-2 text-sm">
            {actions.map((action, index) => (
              <Link
                key={action.to}
                to={action.to}
                className={
                  index === 0
                    ? "rounded-md bg-blue-600 px-3 py-1.5 text-white"
                    : "rounded-md border border-slate-300 px-3 py-1.5 dark:border-indigo-400/30"
                }
              >
                {action.label}
              </Link>
            ))}
          </nav>
        </div>
        {dashboard.isPending && <p className="text-sm">Loading your figures…</p>}
        {dashboard.isError && (
          <p role="alert" className="text-sm text-red-600 dark:text-red-400">
            {errorMessage(dashboard.error)}
          </p>
        )}
        {dashboard.data && <Figures data={dashboard.data} />}
      </div>

      <div className="grid content-start gap-3">
        <SystemStatus />
        <Panel title="Agents ready">
          <PulseGauge
            value={total ? ready / total : 0}
            label={`${ready} of ${total} agents ready`}
            caption={`${ready} / ${total}`}
          />
        </Panel>
        <Panel title="Agents">
          {agents.isError && <p className="text-sm">{errorMessage(agents.error)}</p>}
          <AgentList
            agents={(agents.data ?? []).map((a) => ({
              name: a.title,
              status: a.available ? "Ready" : `Phase ${a.phase}`,
            }))}
          />
        </Panel>
      </div>
    </main>
  );
}
