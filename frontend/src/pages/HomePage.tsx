import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import SystemStatus from "../components/SystemStatus";
import AgentList from "../components/visual/AgentList";
import Panel from "../components/visual/Panel";
import PulseGauge from "../components/visual/PulseGauge";
import { useCurrentUser } from "../hooks/useAuth";
import { listAgents } from "../services/agents";
import { errorMessage, listSessions } from "../services/api";
import { listDatasets } from "../services/datasets";

export default function HomePage() {
  const { data: user } = useCurrentUser();
  const sessions = useQuery({ queryKey: ["sessions"], queryFn: listSessions });
  const agents = useQuery({ queryKey: ["agents"], queryFn: listAgents });
  const ready = agents.data?.filter((a) => a.available).length ?? 0;
  const total = agents.data?.length ?? 0;
  const filters = { search: "", fileType: "" as const, page: 1 };
  const datasets = useQuery({
    queryKey: ["datasets", "list", filters],
    queryFn: () => listDatasets(filters),
  });

  return (
      <main className="mt-4 grid gap-3 lg:grid-cols-[16rem_1fr_16rem]">
        <Panel title="Agents">
          {agents.isError && <p className="text-sm">{errorMessage(agents.error)}</p>}
          <AgentList
            agents={(agents.data ?? []).map((a) => ({
              name: a.title,
              status: a.available ? "Ready" : `Phase ${a.phase}`,
            }))}
          />
        </Panel>

        {/* Softer behind the dashboard, so the text stays easy to read. */}
        <div
          data-mesh-anchor="0.6"
          className="min-h-96 rounded-xl border border-slate-200 p-5 dark:border-indigo-400/20"
        >
          <h1 className="text-xl font-semibold">Welcome, {user?.full_name}</h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
            Signed in as {user?.email}. Prediction, recommendations and reports arrive in later
            phases.
          </p>
          <p className="mt-6 text-sm text-slate-500">Datasets</p>
          <p className="text-3xl font-semibold">
            {datasets.data ? datasets.data.total : datasets.isError ? "Unavailable" : "…"}
          </p>
          <Link
            to="/datasets"
            className="mt-3 inline-block rounded-md bg-blue-600 px-3 py-1.5 text-sm text-white"
          >
            {datasets.data?.total === 0 ? "Upload your first dataset" : "Open datasets"}
          </Link>
          {datasets.data && datasets.data.total > 0 && (
            <Link to="/ask" className="ml-3 text-sm underline">
              Ask a question
            </Link>
          )}
          {datasets.data && datasets.data.items.length > 0 && (
            <>
              <h2 className="mt-6 text-sm font-medium">Recent uploads</h2>
              <ul className="mt-1 space-y-1 text-sm">
                {datasets.data.items.slice(0, 5).map((dataset) => (
                  <li key={dataset.id} className="truncate">
                    <Link to={`/datasets/${dataset.id}`} className="underline">
                      {dataset.name}
                    </Link>
                    {dataset.quality_score !== null && (
                      <span className="text-slate-500"> · quality {dataset.quality_score}</span>
                    )}
                  </li>
                ))}
              </ul>
            </>
          )}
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
          <Panel title="Your active sessions">
            {sessions.isPending && <p className="text-sm">Loading…</p>}
            {sessions.isError && (
              <p role="alert" className="text-sm">
                {errorMessage(sessions.error)}
              </p>
            )}
            <ul className="space-y-1 text-sm">
              {sessions.data?.map((session) => (
                <li key={session.id}>
                  {new Date(session.created_at).toLocaleString()}
                  {session.current && " (this device)"}
                </li>
              ))}
            </ul>
          </Panel>
        </div>
      </main>
  );
}
