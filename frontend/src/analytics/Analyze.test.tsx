import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import AnalyzePage from "../pages/AnalyzePage";
import * as analytics from "../services/analytics";
import * as api from "../services/api";
import * as datasets from "../services/datasets";
import type { ToolInfo, ToolResult } from "../types/analytics";
import type { DatasetDetail } from "../types/datasets";
import { formatCell } from "./format";

vi.mock("../services/api");
vi.mock("../services/analytics");
vi.mock("../services/datasets");

// jsdom has no layout, so the chart library needs a stand-in for this browser feature.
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

const field = { kinds: [], choices: [], default: null, required: false };
const tools: ToolInfo[] = [
  {
    name: "group_by",
    title: "Group and rank",
    description: "Totals per category.",
    level: "descriptive",
    fields: [
      { ...field, name: "group_by", label: "Group by", type: "column", kinds: ["categorical"], required: true },
      {
        ...field,
        name: "aggregate",
        label: "Calculate",
        type: "choice",
        choices: [
          { value: "sum", label: "Total" },
          { value: "count", label: "Count of rows" },
        ],
        default: "sum",
      },
      { ...field, name: "measure", label: "Of column", type: "column", kinds: ["numeric"] },
      { ...field, name: "limit", label: "How many groups", type: "number", default: 10 },
    ],
  },
  {
    name: "correlation",
    title: "Correlation",
    description: "Which columns move together.",
    level: "diagnostic",
    fields: [{ ...field, name: "columns", label: "Columns", type: "columns", kinds: ["numeric"] }],
  },
  {
    name: "trend",
    title: "Trend over time",
    description: "A measure over time.",
    level: "descriptive",
    fields: [{ ...field, name: "date", label: "Date column", type: "column", kinds: ["date"], required: true }],
  },
];

const ranking: ToolResult = {
  tool: "group_by",
  title: "Total units by region",
  level: "descriptive",
  findings: ["North is highest with 1,200."],
  table: {
    columns: [
      { label: "region", format: "text" },
      { label: "Total units", format: "number" },
      { label: "Share of total", format: "percent" },
    ],
    rows: [["North", 1200, 75]],
  },
  chart: { type: "bar", labels: ["North"], series: [{ name: "Total units", values: [1200] }] },
  notes: ["1 row had no value."],
  rows_used: 1200,
  rows_total: 1201,
};

const column = { dtype: "x", missing_count: 0, unique_count: 3 };

function renderAt(path: string) {
  const client = new QueryClient();
  client.setDefaultOptions({ queries: { retry: false } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/analyze/:datasetId?" element={<AnalyzePage />} />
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
  vi.mocked(datasets.getSchema).mockResolvedValue({
    sheet: 0,
    columns: [
      { ...column, position: 0, name: "units", kind: "numeric" },
      { ...column, position: 1, name: "region", kind: "categorical" },
    ],
  });
  vi.mocked(analytics.listTools).mockResolvedValue(tools);
  vi.mocked(analytics.runTool).mockResolvedValue(ranking);
});

describe("analyze page", () => {
  it("runs a tool and shows what the server calculated", async () => {
    const user = renderAt("/analyze");
    await screen.findByRole("option", { name: "sales.csv" });
    await user.selectOptions(screen.getByLabelText("Dataset"), "d1");
    await user.click(await screen.findByRole("button", { name: "Run analysis" }));

    expect(vi.mocked(analytics.runTool).mock.calls[0]![0]).toEqual({
      dataset_id: "d1",
      sheet: 0,
      tool: "group_by",
      params: { group_by: "region", aggregate: "sum", measure: "units", limit: 10 },
    });
    expect(await screen.findByText("North is highest with 1,200.")).toBeInTheDocument();
    const table = screen.getByRole("region", { name: "Result table" });
    expect(within(table).getByRole("row", { name: /North/ })).toHaveTextContent("1,20075.0%");
    expect(screen.getByText("1 row had no value.")).toBeInTheDocument();
    expect(screen.getByText("Used 1,200 of 1,201 rows.")).toBeInTheDocument();
  });

  it("sends no column when only rows are counted", async () => {
    const user = renderAt("/analyze/d1");
    await user.selectOptions(await screen.findByLabelText("Calculate"), "count");
    expect(screen.getByLabelText("Of column")).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Run analysis" }));
    expect(vi.mocked(analytics.runTool).mock.calls[0]![0].params).toEqual({
      group_by: "region",
      aggregate: "count",
      limit: 10,
    });
  });

  it("shows why the server refused", async () => {
    vi.mocked(analytics.runTool).mockRejectedValue(new Error("refused"));
    vi.mocked(api.errorMessage).mockReturnValue("There are no values to measure.");
    const user = renderAt("/analyze/d1");
    await user.click(await screen.findByRole("button", { name: "Run analysis" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("There are no values to measure.");
  });

  it("draws a correlation matrix and drops the earlier result on changing tool", async () => {
    const user = renderAt("/analyze/d1");
    await user.click(await screen.findByRole("button", { name: "Run analysis" }));
    await screen.findByText("North is highest with 1,200.");

    vi.mocked(analytics.runTool).mockResolvedValue({
      ...ranking,
      title: "Correlation",
      findings: ["They move apart."],
      chart: {
        type: "matrix",
        labels: ["a", "b"],
        series: [
          { name: "a", values: [1, -0.5] },
          { name: "b", values: [-0.5, 1] },
        ],
      },
    });
    await user.click(screen.getByRole("button", { name: "Correlation" }));
    expect(screen.queryByText("North is highest with 1,200.")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Run analysis" }));
    const matrix = await screen.findByRole("region", { name: "Correlation matrix" });
    expect(within(matrix).getAllByText("-0.50")).toHaveLength(2);
  });

  it("will not run a tool that needs a column the dataset lacks", async () => {
    const user = renderAt("/analyze/d1");
    await user.click(await screen.findByRole("button", { name: "Trend over time" }));
    expect(screen.getByText(/has no date column/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run analysis" })).toBeDisabled();
  });

  it("asks for a dataset first when there is none", async () => {
    vi.mocked(datasets.listDatasets).mockResolvedValue({ items: [], total: 0, page: 1, page_size: 50 });
    renderAt("/analyze");
    expect(await screen.findByRole("link", { name: "Upload one first." })).toBeInTheDocument();
  });
});

describe("formatCell", () => {
  it("formats by the column's meaning", () => {
    expect(formatCell(1234567.891, "number")).toBe("1,234,567.89");
    expect(formatCell(0.000123456, "number")).toBe("0.0001235");
    expect(formatCell(0.0000004, "p_value")).toBe("< 0.001");
    expect(formatCell(2026, "text")).toBe("2026");
    expect(formatCell(null, "percent")).toBe("n/a");
  });
});
