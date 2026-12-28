import { useId, type ReactNode } from "react";

/** Glass panel with a slow light sheen along its top edge. The frame itself never moves. */
export default function Panel({
  title,
  children,
  className = "",
}: {
  title: string;
  children: ReactNode;
  className?: string;
}) {
  const id = useId();
  return (
    <section
      aria-labelledby={id}
      className={`relative overflow-hidden rounded-xl border border-slate-200 bg-white/80 p-4 backdrop-blur dark:border-indigo-400/20 dark:bg-[#0b1440]/70 ${className}`}
    >
      <span aria-hidden="true" className="anim-sheen absolute inset-x-0 top-0 h-px" />
      <h2 id={id} className="mb-2 text-sm font-medium">
        {title}
      </h2>
      {children}
    </section>
  );
}
