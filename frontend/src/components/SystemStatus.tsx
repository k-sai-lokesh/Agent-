import { useSystemStatus } from "../hooks/useSystemStatus";
import StatusRow, { type ServiceState } from "./StatusRow";
import Panel from "./visual/Panel";

export default function SystemStatus() {
  const { health, readiness } = useSystemStatus();

  const apiState: ServiceState = health.isPending ? "checking" : health.isError ? "down" : "up";
  const databaseState: ServiceState = readiness.isPending
    ? "checking"
    : !readiness.isError && readiness.data.database === "up"
      ? "up"
      : "down";

  return (
    <Panel title="System status">
      <ul aria-live="polite" className="divide-y divide-slate-200 dark:divide-indigo-400/20">
        <StatusRow name="API" state={apiState} />
        <StatusRow name="Database" state={databaseState} />
      </ul>
    </Panel>
  );
}
