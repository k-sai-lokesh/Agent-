import { Navigate, Outlet } from "react-router";
import { useCurrentUser } from "../hooks/useAuth";
import ErrorScreen from "./ErrorScreen";

/**
 * Route guard. This only decides what to show; the API checks every request itself.
 */
export default function AuthGate({ signedIn }: { signedIn: boolean }) {
  const { data: user, isPending, isError, error, refetch } = useCurrentUser();

  if (isPending) {
    return (
      <p role="status" className="flex min-h-screen items-center justify-center text-slate-500">
        Loading…
      </p>
    );
  }
  if (isError && user === undefined) {
    return <ErrorScreen error={error} onRetry={() => void refetch()} />;
  }
  if (signedIn && !user) return <Navigate to="/login" replace />;
  if (!signedIn && user) return <Navigate to="/dashboard" replace />;
  return <Outlet />;
}
