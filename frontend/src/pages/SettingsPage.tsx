import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import ThemeToggle from "../components/ThemeToggle";
import Panel from "../components/visual/Panel";
import GeminiNotice from "../documents/GeminiNotice";
import { useCurrentUser, useDeleteAccount, useUpdateProfile } from "../hooks/useAuth";
import { useGeminiChoice } from "../hooks/useGeminiChoice";
import { changePassword, errorMessage, listSessions, revokeSession } from "../services/api";
import { getDashboard } from "../services/dashboard";

const field =
  "w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-indigo-400/30 dark:bg-[#0b1440]";
const button = "rounded-md bg-blue-600 px-4 py-2 text-sm text-white disabled:opacity-50";

function Problem({ error }: { error: unknown }) {
  return (
    <p role="alert" className="text-sm text-red-600 dark:text-red-400">
      {errorMessage(error)}
    </p>
  );
}

function Done({ children }: { children: string }) {
  return (
    <p role="status" className="text-sm text-emerald-600 dark:text-emerald-400">
      {children}
    </p>
  );
}

function Profile() {
  const { data: user } = useCurrentUser();
  const update = useUpdateProfile();
  const [name, setName] = useState(user?.full_name ?? "");
  const submit = (event: FormEvent) => {
    event.preventDefault();
    update.mutate(name.trim());
  };
  return (
    <Panel title="Profile">
      <form onSubmit={submit} className="grid gap-2">
        <label className="text-sm">
          Name
          <input
            className={field}
            value={name}
            maxLength={100}
            onChange={(event) => setName(event.target.value)}
          />
        </label>
        <p className="text-sm text-slate-500">Email: {user?.email}</p>
        <div>
          <button type="submit" disabled={update.isPending || !name.trim()} className={button}>
            Save name
          </button>
        </div>
        {update.isSuccess && <Done>Saved.</Done>}
        {update.isError && <Problem error={update.error} />}
      </form>
    </Panel>
  );
}

function Password() {
  const client = useQueryClient();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const change = useMutation({
    mutationFn: changePassword,
    onSuccess: async () => {
      setCurrent("");
      setNext("");
      await client.invalidateQueries({ queryKey: ["sessions"] });
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    change.mutate({ current_password: current, new_password: next });
  };
  return (
    <Panel title="Password">
      <form onSubmit={submit} className="grid gap-2">
        <label className="text-sm">
          Current password
          <input
            type="password"
            autoComplete="current-password"
            className={field}
            value={current}
            maxLength={128}
            onChange={(event) => setCurrent(event.target.value)}
          />
        </label>
        <label className="text-sm">
          New password (at least 10 characters)
          <input
            type="password"
            autoComplete="new-password"
            className={field}
            value={next}
            maxLength={128}
            onChange={(event) => setNext(event.target.value)}
          />
        </label>
        <div>
          <button
            type="submit"
            disabled={change.isPending || !current || next.length < 10}
            className={button}
          >
            Change password
          </button>
        </div>
        {change.isSuccess && <Done>Password changed. Your other devices were signed out.</Done>}
        {change.isError && <Problem error={change.error} />}
      </form>
    </Panel>
  );
}

function Sessions() {
  const client = useQueryClient();
  const sessions = useQuery({ queryKey: ["sessions"], queryFn: listSessions });
  const revoke = useMutation({
    mutationFn: revokeSession,
    onSettled: () => client.invalidateQueries({ queryKey: ["sessions"] }),
  });
  return (
    <Panel title="Signed-in devices">
      {sessions.isPending && <p className="text-sm">Loading…</p>}
      {sessions.isError && <Problem error={sessions.error} />}
      <ul className="space-y-1 text-sm">
        {sessions.data?.map((session) => (
          <li key={session.id} className="flex items-center justify-between gap-3">
            <span>
              Signed in {new Date(session.created_at).toLocaleString()}
              {session.current && " (this device)"}
            </span>
            {!session.current && (
              <button
                type="button"
                onClick={() => revoke.mutate(session.id)}
                disabled={revoke.isPending}
                className="underline"
              >
                Sign out
              </button>
            )}
          </li>
        ))}
      </ul>
      {revoke.isError && <Problem error={revoke.error} />}
    </Panel>
  );
}

function Gemini() {
  const gemini = useGeminiChoice();
  return (
    <Panel title="AI provider">
      {gemini.available ? (
        <>
          <p className="text-sm">Gemini is set up on this server ({gemini.model}).</p>
          <label className="mt-2 flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={gemini.use}
              onChange={(event) => gemini.choose(event.target.checked)}
            />
            Use Gemini for questions by default
          </label>
          <GeminiNotice sends="your questions, column names, computed results and passages from documents you shared" />
        </>
      ) : (
        <p className="text-sm">
          No AI model is set up, so the built-in rules are used. To use Gemini, add GEMINI_API_KEY
          to the server's .env file and restart it.
        </p>
      )}
      <p className="mt-2 text-xs text-slate-500">
        The key stays on the server. It is never shown or entered here.
      </p>
    </Panel>
  );
}

function YourData() {
  const totals = useQuery({ queryKey: ["dashboard"], queryFn: getDashboard }).data?.totals;
  const remove = useDeleteAccount();
  const [confirming, setConfirming] = useState(false);
  const [password, setPassword] = useState("");
  const submit = (event: FormEvent) => {
    event.preventDefault();
    remove.mutate(password);
  };
  return (
    <Panel title="Your data">
      {totals && (
        <p className="text-sm">
          {totals.datasets} dataset(s), {totals.documents} document(s), {totals.questions}{" "}
          question(s) and {totals.models} trained model record(s). Datasets and documents can be
          deleted one at a time on their own pages.
        </p>
      )}
      {!confirming ? (
        <button
          type="button"
          onClick={() => setConfirming(true)}
          className="mt-3 rounded-md border border-red-500 px-3 py-1.5 text-sm text-red-600 dark:text-red-400"
        >
          Delete my account…
        </button>
      ) : (
        <form onSubmit={submit} className="mt-3 grid gap-2">
          <p className="text-sm font-medium">
            This permanently deletes your account, files and history. It cannot be undone.
          </p>
          <label className="text-sm">
            Your password
            <input
              type="password"
              autoComplete="current-password"
              className={field}
              value={password}
              maxLength={128}
              onChange={(event) => setPassword(event.target.value)}
            />
          </label>
          <div className="flex gap-2">
            <button
              type="submit"
              disabled={remove.isPending || !password}
              className="rounded-md bg-red-600 px-4 py-2 text-sm text-white disabled:opacity-50"
            >
              Delete everything
            </button>
            <button
              type="button"
              onClick={() => {
                setConfirming(false);
                setPassword("");
                remove.reset();
              }}
              className="text-sm underline"
            >
              Cancel
            </button>
          </div>
          {remove.isError && <Problem error={remove.error} />}
        </form>
      )}
    </Panel>
  );
}

export default function SettingsPage() {
  return (
    <main data-mesh-anchor="0.3" className="mt-4 grid gap-3">
      <h1 className="text-lg font-semibold">Settings</h1>
      <div className="grid items-start gap-3 md:grid-cols-2">
        <Profile />
        <Password />
        <Sessions />
        <Panel title="Appearance">
          <ThemeToggle />
        </Panel>
        <Gemini />
        <YourData />
      </div>
    </main>
  );
}
