import { Link } from "react-router";
import { errorDetails, errorMessage } from "../services/api";
import ThemeToggle from "./ThemeToggle";

/**
 * Full-page error with a way out. Technical details are shown only by the
 * development server, never in a production build.
 */
export default function ErrorScreen({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const details = import.meta.env.DEV ? errorDetails(error) : null;
  return (
    <div className="mx-auto flex min-h-screen max-w-lg flex-col px-4">
      <header className="flex items-center justify-between py-4">
        <Link to="/" className="text-xl font-semibold text-blue-700 dark:text-cyan-400">
          AgentIQ
        </Link>
        <ThemeToggle />
      </header>

      <main
        role="alert"
        className="mt-16 rounded-xl border border-slate-200 bg-white/90 p-6 dark:border-indigo-400/20 dark:bg-slate-950/90"
      >
        <h1 className="text-lg font-semibold">This page could not load</h1>
        <p className="mt-2 text-slate-600 dark:text-slate-300">{errorMessage(error)}</p>
        <div className="mt-5 flex items-center gap-4">
          <button
            type="button"
            className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
            onClick={onRetry}
          >
            Try again
          </button>
          <Link to="/" className="text-sm underline">
            Back to home
          </Link>
        </div>

        {details && (
          <div className="mt-6 border-t border-slate-200 pt-4 text-sm dark:border-indigo-400/20">
            <p className="font-medium">Developer details (not shown in production)</p>
            <pre className="mt-2 overflow-x-auto whitespace-pre-wrap break-words rounded-md bg-slate-100 p-3 text-xs dark:bg-slate-900">
              {details}
            </pre>
          </div>
        )}
      </main>
    </div>
  );
}
