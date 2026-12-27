export type ServiceState = "up" | "down" | "checking";

const styles: Record<ServiceState, { dot: string; label: string }> = {
  up: { dot: "bg-emerald-500", label: "Online" },
  down: { dot: "bg-red-500", label: "Offline" },
  checking: { dot: "bg-slate-400", label: "Checking" },
};

export default function StatusRow({ name, state }: { name: string; state: ServiceState }) {
  const style = styles[state];
  return (
    <li className="flex items-center justify-between py-3">
      <span>{name}</span>
      <span className="flex items-center gap-2 text-sm">
        <span aria-hidden="true" className={`size-2 rounded-full ${style.dot}`} />
        {style.label}
      </span>
    </li>
  );
}
