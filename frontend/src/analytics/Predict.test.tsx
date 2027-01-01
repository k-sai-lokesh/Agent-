import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import PredictPage from "../pages/PredictPage";
import * as analytics from "../services/analytics";
import * as api from "../services/api";
import * as datasets from "../services/datasets";
import * as predictions from "../services/predictions";
import type { ToolInfo, ToolResult } from "../types/analytics";
import type { SavedModel } from "../types/predictions";

vi.mock("../services/api");
vi.mock("../services/analytics");
vi.mock("../services/datasets");
vi.mock("../services/predictions");

beforeAll(() => {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
});

const field = { kinds: [], choices: [], default: null, required: false };
const tools: ToolInfo[] = [
  {
    name: "predict",
    title: "Predict a column",
    description: "Trains and tests models.",
    level: "predictive",
    fields: [
      { ...field, name: "target", label: "Predict", type: "column", kinds: ["numeric", "boolean"], required: true },
    ],
  },
  {
    name: "forecast",
    title: "Forecast",
    description: "Looks ahead in time.",
    level: "predictive",
    fields: [{ ...field, name: "date", label: "Date column", type: "column", kinds: ["date"], required: true }],
  },
];

const result: ToolResult = {
  tool: "predict",
  title: "Predict revenue",
  level: "predictive",
  findings: ["Random forest was chosen to predict 'revenue'."],
  table: { columns: [{ label: "Model", format: "text" }], rows: [["Random forest"]] },
  chart: null,
  sections: [
    {
      title: "Some test rows: real and predicted",
      table: { columns: [{ label: "Real", format: "number" }], rows: [[41]] },
      chart: null,
    },
  ],
  notes: [],
  rows_used: 100,
  rows_total: 100,
};

const saved: SavedModel = {
  id: "m1",
  dataset_id: "d1",
  sheet: 0,
  kind: "predict",
  target: "revenue",
  algorithm: "Random forest",
  rows_used: 100,
  created_at: "2026-12-31T10:00:00Z",
  result,
};

const column = { missing: 0, unique: 10, samples: [] };

function renderPage() {
  const client = new QueryClient();
  client.setDefaultOptions({ queries: { retry: false } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/predict/d1"]}>
        <Routes>
          <Route path="/predict/:datasetId?" element={<PredictPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

beforeEach(() => {
  vi.resetAllMocks();
  const sales = {
    id: "d1", name: "sales.csv", file_type: "csv" as const, size_bytes: 500,
    created_at: saved.created_at, sheet_count: 1, row_count: 100, column_count: 3,
    quality_score: null, sheets: [],
  };
  vi.mocked(datasets.listDatasets).mockResolvedValue({ items: [sales], total: 1, page: 1, page_size: 50 });
  vi.mocked(datasets.getDataset).mockResolvedValue(sales);
  vi.mocked(datasets.getSchema).mockResolvedValue({
    sheet: 0,
    name: "data",
    row_count: 100,
    columns: [
      { ...column, position: 0, name: "units", kind: "numeric" },
      { ...column, position: 1, name: "revenue", kind: "numeric" },
      { ...column, position: 2, name: "date", kind: "date" },
    ],
  } as never);
  vi.mocked(analytics.listTools).mockResolvedValue(tools);
  vi.mocked(predictions.listTargets).mockResolvedValue([
    { column: "revenue", task: "regression", reason: "'revenue' is a number.", suggested: true, yes_no: false },
    { column: "units", task: "regression", reason: "'units' is a number too.", suggested: false, yes_no: false },
  ]);
  vi.mocked(predictions.listModels).mockResolvedValue({ items: [], total: 0, page: 1, page_size: 10 });
  vi.mocked(predictions.trainModel).mockResolvedValue(saved);
  vi.mocked(api.errorMessage).mockReturnValue("There are too few rows.");
});

describe("Predict page", () => {
  it("starts with the suggested column and shows what was measured", async () => {
    const user = renderPage();
    expect(await screen.findByText("'revenue' is a number.")).toBeInTheDocument();

    await user.click(await screen.findByRole("button", { name: "Train and compare models" }));
    expect(await screen.findByText(/Random forest was chosen/)).toBeInTheDocument();
    expect(predictions.trainModel).toHaveBeenCalledWith({
      dataset_id: "d1",
      sheet: 0,
      params: { target: "revenue" },
    });
    const extra = screen.getByRole("region", { name: "Some test rows: real and predicted" });
    expect(within(extra).getByText("41")).toBeInTheDocument();
  });

  it("uses the column the person picks", async () => {
    const user = renderPage();
    await user.click(await screen.findByRole("button", { name: "units" }));
    await user.click(screen.getByRole("button", { name: "Train and compare models" }));
    await screen.findByText(/Random forest was chosen/);
    expect(vi.mocked(predictions.trainModel).mock.calls[0]![0].params).toEqual({ target: "units" });
  });

  it("shows why a model could not be trained", async () => {
    vi.mocked(predictions.trainModel).mockRejectedValue(new Error("422"));
    const user = renderPage();
    await user.click(await screen.findByRole("button", { name: "Train and compare models" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("There are too few rows.");
  });

  it("opens a saved model", async () => {
    vi.mocked(predictions.listModels).mockResolvedValue({ items: [saved], total: 1, page: 1, page_size: 10 });
    vi.mocked(predictions.getModel).mockResolvedValue(saved);
    const user = renderPage();
    await user.click(await screen.findByRole("button", { name: /Prediction of revenue/ }));
    expect(await screen.findByText(/Random forest was chosen/)).toBeInTheDocument();
  });
});
