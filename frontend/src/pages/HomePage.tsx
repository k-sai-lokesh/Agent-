import SystemStatus from "../components/SystemStatus";
import { useCurrentUser, useLogout } from "../hooks/useAuth";
import { errorMessage } from "../services/api";

export default function HomePage() {
  const { data: user } = useCurrentUser();
  const logout = useLogout();

  return (
    <main className="mx-auto max-w-md px-6 py-12">
      <header className="flex items-center justify-between">
        <p className="text-2xl font-semibold text-blue-700 dark:text-cyan-400">AgentIQ</p>
        <button
          type="button"
          onClick={() => logout.mutate()}
          disabled={logout.isPending}
          className="rounded-md border border-slate-300 px-3 py-1 text-sm dark:border-slate-700"
        >
          Sign out
        </button>
      </header>
      {logout.isError && (
        <p role="alert" className="mt-3 text-sm text-red-600 dark:text-red-400">
          {errorMessage(logout.error)}
        </p>
      )}
      <h1 className="mt-10 text-xl">Welcome, {user?.full_name}</h1>
      <p className="mb-8 mt-1 text-sm text-slate-600 dark:text-slate-400">
        Signed in as {user?.email}. Dataset upload arrives in the next phase.
      </p>
      <SystemStatus />
    </main>
  );
}
