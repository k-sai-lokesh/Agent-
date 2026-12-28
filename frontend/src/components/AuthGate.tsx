import { Navigate, Outlet } from "react-router";
import { useCurrentUser } from "../hooks/useAuth";
import { errorMessage } from "../services/api";

/**
 * Route guard. This only decides what to show; the API checks every request itself.
 */
export default function AuthGate({ signedIn }: { signedIn: boolean }) {
  const { data: user, isPending, isError, error, refetch } = useCurrentUser();

  if (isPending) return <p className="p-6">Loading…</p>;
  if (isError && user === undefined) {
    return (
      <div role="alert" className="p-6">
        <p>{errorMessage(error)}</p>
        <button type="button" className="mt-3 underline" onClick={() => void refetch()}>
          Try again
        </button>
      </div>
    );
  }
  if (signedIn && !user) return <Navigate to="/login" replace />;
  if (!signedIn && user) return <Navigate to="/dashboard" replace />;
  return <Outlet />;
}
