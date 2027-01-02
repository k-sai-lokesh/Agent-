import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import AskPage from "../pages/AskPage";
import * as agents from "../services/agents";
import * as api from "../services/api";
import * as datasets from "../services/datasets";
import type { Execution } from "../types/agents";
import type { DatasetDetail } from "../types/datasets";

vi.mock("../services/api");
vi.mock("../services/agents");
vi.mock("../services/datasets");

const sales: DatasetDetail = {
  id: "d1",
  name: "sales.csv",
  file_type: "csv",
  size_bytes: 500,
  created_at: "2026-12-28T00:00:00Z",
  sheet_count: 1,
  row_count: 3,
  column_count: 2,
  quality_score: null,
  sheets: [],
};

const step = { started_at: "2026-12-30T09:00:00Z", duration_ms: 4, attempts: 1, error: null };
const run: Execution = {
  id: "r1",
  dataset_id: "d1",
  sheet: 0,
  question: "Predict sales",
  status: "not_available",
  created_at: "2026-12-30T09:00:00Z",
  duration_ms: 20,
  mode: "rules",
  answer: ["Prediction and forecasting are not built yet (Phase 8)."],
  plan: { tasks: [], assumptions: ["I read 'sales' as the column 'revenue'."], notes: [] },
  steps: [
    { ...step, agent: "data_engineer", task: "Load", status: "completed", summary: "Loaded 3 rows.", attempts: 2 },
    { ...step, agent: "predictive", task: "Requested by the question", status: "skipped", summary: "Not built." },
    { ...step, agent: "descriptive", task: "Trend", status: "failed", summary: "", error: "No date column." },
  ],
  results: [],
  warnings: [],
  suggestions: [],
};

function renderAt(path: string) {
  const client = new QueryClient();
  client.setDefaultOptions({ queries: { retry: false } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/ask/:datasetId?" element={<AskPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(datasets.listDatasets).mockResolvedValue({
    items: [sales],
    total: 1,
    page: 1,
    page_size: 50,
  });
  vi.mocked(datasets.getDataset).mockResolvedValue(sales);
  vi.mocked(agents.listAgents).mockResolvedValue([
    { name: "data_engineer", title: "Data engineer", description: "", available: true, phase: 6 },
  ]);
  vi.mocked(agents.getSuggestions).mockResolvedValue(["Rank region by revenue"]);
  vi.mocked(agents.listExecutions).mockResolvedValue({ items: [], total: 0, page: 1, page_size: 10 });
  vi.mocked(agents.askQuestion).mockResolvedValue(run);
  vi.mocked(agents.getLlm).mockResolvedValue({ available: false, model: null });
  localStorage.clear();
});

describe("ask page", () => {
  it("asks a typed question and shows the answer and every agent step", async () => {
    const user = renderAt("/ask/d1");
    expect(screen.getByText(/no AI model is used/)).toBeInTheDocument();
    const button = screen.getByRole("button", { name: "Ask" });
    expect(button).toBeDisabled();
    await user.type(screen.getByRole("textbox", { name: "Question" }), "Predict sales");
    await user.click(button);

    expect(vi.mocked(agents.askQuestion).mock.calls[0]![0]).toEqual({
      dataset_id: "d1",
      sheet: 0,
      question: "Predict sales",
      use_gemini: false,
    });
    expect(await screen.findByText(/not built yet \(Phase 8\)/)).toBeInTheDocument();
    expect(screen.getByText("I read 'sales' as the column 'revenue'.")).toBeInTheDocument();
    const steps = within(screen.getByRole("list", { name: "Agent steps" })).getAllByRole("listitem");
    expect(steps).toHaveLength(3);
    expect(steps[0]).toHaveTextContent("Data engineer · Load");
    expect(steps[0]).toHaveTextContent("after 2 attempts");
    expect(steps[1]).toHaveTextContent("skipped");
    expect(steps[2]).toHaveTextContent("No date column.");
  });

  it("offers Gemini when the server has a key, says what is sent, and can be switched off", async () => {
    vi.mocked(agents.getLlm).mockResolvedValue({ available: true, model: "gemini-x" });
    vi.mocked(agents.askQuestion).mockResolvedValue({
      ...run,
      mode: "gemini",
      narrative: "North leads.",
    });
    const user = renderAt("/ask/d1");
    const box = await screen.findByRole("checkbox", { name: /Use Gemini \(gemini-x\)/ });
    expect(box).toBeChecked();
    expect(screen.getByText(/to Google/)).toHaveTextContent("never the rows themselves");

    await user.click(await screen.findByRole("button", { name: "Rank region by revenue" }));
    expect(vi.mocked(agents.askQuestion).mock.calls[0]![0].use_gemini).toBe(true);
    expect(await screen.findByText("North leads.")).toBeInTheDocument();
    expect(screen.getByText(/question read by Gemini/)).toBeInTheDocument();

    await user.click(box);
    await user.click(screen.getByRole("button", { name: "Ask" }));
    expect(vi.mocked(agents.askQuestion).mock.calls[1]![0].use_gemini).toBe(false);
    expect(screen.getByText(/no AI model is used/)).toBeInTheDocument();
  });

  it("asks an example question in one click", async () => {
    const user = renderAt("/ask/d1");
    await user.click(await screen.findByRole("button", { name: "Rank region by revenue" }));
    expect(vi.mocked(agents.askQuestion).mock.calls[0]![0].question).toBe("Rank region by revenue");
  });

  it("opens an earlier question", async () => {
    vi.mocked(agents.listExecutions).mockResolvedValue({
      items: [run],
      total: 1,
      page: 1,
      page_size: 10,
    });
    vi.mocked(agents.getExecution).mockResolvedValue(run);
    const user = renderAt("/ask/d1");
    await user.click(await screen.findByRole("button", { name: /Predict sales/ }));
    expect(await screen.findByRole("list", { name: "Agent steps" })).toBeInTheDocument();
    expect(agents.getExecution).toHaveBeenCalledWith("r1");
    expect(agents.askQuestion).not.toHaveBeenCalled();
  });

  it("says why a question could not be run", async () => {
    vi.mocked(agents.askQuestion).mockRejectedValue(new Error("x"));
    vi.mocked(api.errorMessage).mockReturnValue("The stored file is missing.");
    const user = renderAt("/ask/d1");
    await user.click(await screen.findByRole("button", { name: "Rank region by revenue" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The stored file is missing.");
    expect(screen.queryByRole("list", { name: "Agent steps" })).not.toBeInTheDocument();
  });
});
