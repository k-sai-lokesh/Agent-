import { Suspense } from "react";
import { NavLink, Outlet } from "react-router";
import ThemeToggle from "../components/ThemeToggle";
import { useLogout } from "../hooks/useAuth";
import { errorMessage } from "../services/api";

const links = [
  { to: "/dashboard", label: "Dashboard" },
  { to: "/datasets", label: "Datasets" },
  { to: "/ask", label: "Ask" },
  { to: "/analyze", label: "Analyze" },
  { to: "/predict", label: "Predict" },
  { to: "/documents", label: "Documents" },
  { to: "/reports", label: "Reports" },
  { to: "/agents", label: "Agents" },
  { to: "/settings", label: "Settings" },
];

/** Header and navigation shared by the signed-in pages. */
export default function AppLayout() {
  const logout = useLogout();
  return (
    <div className="mx-auto max-w-6xl px-4 py-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <span className="text-xl font-semibold text-blue-700 dark:text-cyan-400">AgentIQ</span>
        <nav aria-label="Main" className="flex flex-wrap gap-1 text-sm">
          {links.map((link) => (
            <NavLink
              key={link.to}
              to={link.to}
              className="rounded-md px-3 py-1 aria-[current=page]:bg-blue-600 aria-[current=page]:text-white"
            >
              {link.label}
            </NavLink>
          ))}
        </nav>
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
      <Suspense fallback={<p className="mt-4 text-sm">Loading…</p>}>
        <Outlet />
      </Suspense>
    </div>
  );
}
