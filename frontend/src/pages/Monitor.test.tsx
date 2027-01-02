import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as agents from "../services/agents";
import * as api from "../services/api";
import * as dashboard from "../services/dashboard";
import * as datasets from "../services/datasets";
import type { AgentStatus, Execution, Progress } from "../types/agents";
import AgentsPage from "./AgentsPage";
import AskPage from "./AskPage";
import SettingsPage from "./SettingsPage";

vi.mock("../services/api");
vi.mock("../services/agents");
vi.mock("../services/dashboard");
vi.mock("../services/datasets");

const at = "2027-01-02T03:00:00Z";
const asha = { id: "1", email: "asha@example.com", full_name: "Asha", created_at: at };
const step = {
  agent: "descriptive",
  task: "Rank region by revenue",
  status: "completed" as const,
  started_at: at,
  duration_ms: 4,
  attempts: 1,
  summary: "North leads.",
  error: null,
};
const agent: AgentStatus = {
  name: "descriptive",
  title: "Descriptive analyst",
  description: "Answers what happened.",
  available: true,
  phase: 6,
  completed: 2,
  failed: 0,
  skipped: 0,
  average_ms: 4.5,
  last_run_at: at,
  recent: [{ ...step, request_id: "r1", dataset_id: "d1", sheet: 0, question: "Who leads?" }],
};

function renderAt(path: string) {
  const client = new QueryClient();
  client.setDefaultOptions({ queries: { retry: false } });
  client.setQueryData(["me"], asha);
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/agents" element={<AgentsPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/ask/:datasetId?" element={<AskPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

beforeEach(() => {
  vi.resetAllMocks();
  localStorage.clear();
  vi.mocked(api.getCurrentUser).mockResolvedValue(asha);
  vi.mocked(agents.getLlm).mockResolvedValue({ available: false, model: null });
  vi.mocked(agents.listAgents).mockResolvedValue([agent]);
  vi.mocked(agents.getSuggestions).mockResolvedValue([]);
  vi.mocked(agents.listExecutions).mockResolvedValue({ items: [], total: 0, page: 1, page_size: 10 });
  vi.mocked(datasets.listDatasets).mockResolvedValue({ items: [], total: 0, page: 1, page_size: 50 });
});

describe("agents page", () => {
  it("shows what each agent did and links to the question", async () => {
    vi.mocked(agents.getAgentStatus).mockResolvedValue([
      agent,
      { ...agent, name: "report", title: "Report writer", available: false, phase: 13,
        completed: 0, average_ms: null, last_run_at: null, recent: [] },
    ]);
    renderAt("/agents");
    const work = await screen.findByRole("list", { name: "Recent work by Descriptive analyst" });
    expect(work).toHaveTextContent("North leads.");
    expect(within(work).getByRole("link")).toHaveAttribute("href", "/ask/d1?run=r1&sheet=0");
    const report = screen.getByRole("region", { name: "Report writer" });
    expect(report).toHaveTextContent("Not built yet (Phase 13)");
    expect(report).toHaveTextContent("No work recorded yet.");
  });
});

describe("live progress", () => {
  it("shows each agent while the run is still going", async () => {
    let report!: (progress: Progress) => void;
    vi.mocked(agents.askQuestion).mockImplementation((_request, onProgress) => {
      report = onProgress!;
      return new Promise<Execution>(() => {}); // still running
    });
    const user = renderAt("/ask/d1");
    await user.type(await screen.findByRole("textbox", { name: "Question" }), "Who leads?");
    await user.click(screen.getByRole("button", { name: "Ask" }));

    act(() => report({ type: "working", agent: "descriptive" }));
    const panel = screen.getByRole("region", { name: "Agents at work" });
    expect(panel).toHaveTextContent("Descriptive analyst is working");
    act(() => report({ type: "step", step }));
    expect(panel).not.toHaveTextContent("is working");
    expect(panel).toHaveTextContent("North leads.");
  });
});

describe("settings", () => {
  beforeEach(() => {
    vi.mocked(api.errorMessage).mockReturnValue("Your current password is wrong");
    vi.mocked(api.listSessions).mockResolvedValue([
      { id: "s1", created_at: at, expires_at: at, current: true },
      { id: "s2", created_at: at, expires_at: at, current: false },
    ]);
    vi.mocked(dashboard.getDashboard).mockResolvedValue({
      totals: { datasets: 2, rows: 10, questions: 3, models: 0, documents: 1, reports: 0 },
      quality: { average: null, checked: 0, lowest: [] },
      activity: [],
      usage: [],
      outcomes: {},
    });
  });

  it("changes the name, and signs out only other devices", async () => {
    vi.mocked(api.updateProfile).mockResolvedValue({ ...asha, full_name: "Asha Rao" });
    vi.mocked(api.revokeSession).mockResolvedValue();
    const user = renderAt("/settings");

    await user.clear(screen.getByRole("textbox", { name: "Name" }));
    await user.type(screen.getByRole("textbox", { name: "Name" }), "Asha Rao");
    await user.click(screen.getByRole("button", { name: "Save name" }));
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(vi.mocked(api.updateProfile).mock.calls[0]![0]).toBe("Asha Rao");

    const buttons = await screen.findAllByRole("button", { name: "Sign out" });
    expect(buttons).toHaveLength(1);
    await user.click(buttons[0]!);
    expect(vi.mocked(api.revokeSession).mock.calls[0]![0]).toBe("s2");
    expect(screen.getByText(/No AI model is set up/)).toBeInTheDocument();
  });

  it("asks for the password before deleting the account", async () => {
    vi.mocked(api.deleteAccount).mockRejectedValue(new Error("403"));
    const user = renderAt("/settings");
    await user.click(screen.getByRole("button", { name: "Delete my account…" }));
    const remove = screen.getByRole("button", { name: "Delete everything" });
    expect(remove).toBeDisabled();
    await user.type(screen.getByLabelText("Your password"), "wrong");
    await user.click(remove);
    expect(await screen.findByRole("alert")).toHaveTextContent("Your current password is wrong");
    expect(vi.mocked(api.deleteAccount).mock.calls[0]![0]).toBe("wrong");
  });
});
