import { useQuery } from "@tanstack/react-query";
import SystemStatus from "../components/SystemStatus";
import ThemeToggle from "../components/ThemeToggle";
import AgentList from "../components/visual/AgentList";
import Panel from "../components/visual/Panel";
import PulseGauge from "../components/visual/PulseGauge";
import WireMesh from "../components/visual/WireMesh";
import { agents } from "../data/agents";
import { useCurrentUser, useLogout } from "../hooks/useAuth";
import { errorMessage, listSessions } from "../services/api";

export default function HomePage() {
  const { data: user } = useCurrentUser();
  const logout = useLogout();
  const sessions = useQuery({ queryKey: ["sessions"], queryFn: listSessions });

  return (
    <div className="mx-auto max-w-6xl px-4 py-4">
      <header className="flex items-center justify-between gap-3">
        <span className="text-xl font-semibold text-blue-700 dark:text-cyan-400">AgentIQ</span>
        <div className="flex gap-2">
          <ThemeToggle />
          <button
            type="button"
            onClick={() => logout.mutate()}
            disabled={logout.isPending}
            className="rounded-md border border-slate-300 px-3 py-1 text-sm dark:border-indigo-400/30"
          >
            Sign out
          </button>
        </div>
      </header>
      {logout.isError && (
        <p role="alert" className="mt-3 text-sm text-red-600 dark:text-red-400">
          {errorMessage(logout.error)}
        </p>
      )}

      <main className="mt-4 grid gap-3 lg:grid-cols-[16rem_1fr_16rem]">
        <Panel title="Agents">
          <AgentList showStatus />
        </Panel>

        <div className="relative min-h-96 overflow-hidden rounded-xl border border-indigo-400/20 bg-[#070d2e] text-slate-100">
          <div className="absolute inset-x-0 bottom-0 top-20">
            <WireMesh />
          </div>
          <div className="relative p-5">
            <h1 className="text-xl font-semibold">Welcome, {user?.full_name}</h1>
            <p className="mt-1 text-sm text-slate-300">
              Signed in as {user?.email}. Dataset upload arrives in the next phase.
            </p>
          </div>
        </div>

        <div className="grid content-start gap-3">
          <SystemStatus />
          <Panel title="Agents ready">
            <PulseGauge
              value={0}
              label={`0 of ${agents.length} agents ready`}
              caption={`0 / ${agents.length}`}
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
    </div>
  );
}
