import { useSystemStatus } from "../hooks/useSystemStatus";
import StatusRow, { type ServiceState } from "./StatusRow";

export default function SystemStatus() {
  const { health, readiness } = useSystemStatus();

  const apiState: ServiceState = health.isPending ? "checking" : health.isError ? "down" : "up";
  const databaseState: ServiceState = readiness.isPending
    ? "checking"
    : !readiness.isError && readiness.data.database === "up"
      ? "up"
      : "down";

  return (
    <section
      aria-labelledby="status-heading"
      className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
    >
      <h2 id="status-heading" className="font-medium">
        System status
      </h2>
      <ul aria-live="polite" className="mt-2 divide-y divide-slate-200 dark:divide-slate-800">
        <StatusRow name="API" state={apiState} />
        <StatusRow name="Database" state={databaseState} />
      </ul>
    </section>
  );
}
