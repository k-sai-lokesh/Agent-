import StatusRow, { type ServiceState } from "./components/StatusRow";
import { useSystemStatus } from "./hooks/useSystemStatus";

export default function App() {
  const { health, readiness } = useSystemStatus();

  const apiState: ServiceState = health.isPending ? "checking" : health.isError ? "down" : "up";
  const databaseState: ServiceState = readiness.isPending
    ? "checking"
    : !readiness.isError && readiness.data.database === "up"
      ? "up"
      : "down";

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-6">
      <h1 className="text-3xl font-semibold text-blue-700 dark:text-cyan-400">AgentIQ</h1>
      <p className="mt-1 text-slate-600 dark:text-slate-400">
        Think Beyond Data. Decide with Intelligence.
      </p>
      <section
        aria-labelledby="status-heading"
        className="mt-8 rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
      >
        <h2 id="status-heading" className="font-medium">
          System status
        </h2>
        <ul
          aria-live="polite"
          className="mt-2 divide-y divide-slate-200 dark:divide-slate-800"
        >
          <StatusRow name="API" state={apiState} />
          <StatusRow name="Database" state={databaseState} />
        </ul>
      </section>
    </main>
  );
}
