import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import DatasetsPage from "../pages/DatasetsPage";
import * as api from "../services/api";
import * as datasets from "../services/datasets";
import type { DatasetDetail, QualityReport, SheetInfo } from "../types/datasets";

vi.mock("../services/api");
vi.mock("../services/datasets");

const sheet: SheetInfo = {
  position: 0,
  name: "data",
  row_count: 1200,
  column_count: 2,
  duplicate_row_count: 3,
  memory_bytes: 2048,
  header_detected: true,
  delimiter: ",",
  encoding: "utf-8",
  warnings: ["2 row(s) had too few values."],
};

const sales: DatasetDetail = {
  id: "d1",
  name: "sales.csv",
  file_type: "csv",
  size_bytes: 500,
  created_at: "2026-12-28T00:00:00Z",
  sheet_count: 1,
  row_count: 1200,
  column_count: 2,
  quality_score: 98.5,
  sheets: [sheet],
};

const report: QualityReport = {
  score: 98.5,
  sheets: [
    {
      position: 0,
      name: "data",
      score: 98.5,
      row_count: 1200,
      column_count: 2,
      dimensions: [
        { key: "completeness", label: "Completeness", score: 99.8, problems: 4, checked: 2400 },
        { key: "uniqueness", label: "Uniqueness", score: 99.7, problems: 3, checked: 1200 },
      ],
      issues: [{ severity: "low", column: "units", message: "4 value(s) are missing (0.3%)." }],
      columns: [
        {
          name: "units",
          kind: "numeric",
          score: 99.6,
          missing_count: 4,
          unique_count: 9,
          invalid_count: 0,
          inconsistent_count: 0,
          outliers: null,
          stats: { min: 1, max: 29, mean: 9.5, median: 9, std: 3 },
          first_date: null,
          last_date: null,
          top_values: [],
        },
      ],
    },
  ],
};

function renderAt(path: string) {
  const client = new QueryClient();
  client.setDefaultOptions({ queries: { retry: false } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/datasets/:datasetId?" element={<DatasetsPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

const page = (items: DatasetDetail[]) => ({ items, total: items.length, page: 1, page_size: 10 });

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(datasets.listDatasets).mockResolvedValue(page([sales]));
  vi.mocked(datasets.getDataset).mockResolvedValue(sales);
  vi.mocked(datasets.getSchema).mockResolvedValue({
    sheet: 0,
    columns: [
      { position: 0, name: "units", kind: "numeric", dtype: "Int64", missing_count: 4, unique_count: 9 },
    ],
  });
  vi.mocked(datasets.getQuality).mockResolvedValue(report);
  vi.mocked(datasets.getPreview).mockResolvedValue({
    sheet: 0,
    columns: ["units", "region"],
    rows: [[7, null]],
    total_rows: 1200,
  });
});

describe("datasets page", () => {
  it("shows what the server calculated", async () => {
    renderAt("/datasets/d1");
    const columns = await screen.findByRole("region", { name: "Column details" });
    expect(within(columns).getByRole("row", { name: /units/ })).toHaveTextContent("numeric");
    expect(screen.getByText("2 row(s) had too few values.")).toBeInTheDocument();
    expect(screen.getByText("2.0 KB")).toBeInTheDocument();
    const preview = await screen.findByRole("region", { name: "Data preview" });
    expect(within(preview).getByText("missing")).toBeInTheDocument();
    expect(screen.getByText("First 1 of 1,200 rows.")).toBeInTheDocument();
  });

  it("shows the score, how it was reached and what was found", async () => {
    renderAt("/datasets/d1");
    expect(await screen.findByRole("meter", { name: "Completeness" })).toHaveAttribute(
      "aria-valuenow",
      "99.8",
    );
    expect(screen.getByText("4 of 2,400 cells missing")).toBeInTheDocument();
    expect(screen.getByText(/4 value\(s\) are missing/)).toBeInTheDocument();
    expect(screen.getByText("How is this score calculated?")).toBeInTheDocument();
    expect(await screen.findByText("1 to 29, median 9")).toBeInTheDocument();
  });

  it("offers a check for a dataset that has no report", async () => {
    vi.mocked(datasets.getQuality).mockResolvedValue(null);
    vi.mocked(datasets.checkQuality).mockResolvedValue(report);
    const user = renderAt("/datasets/d1");
    await user.click(await screen.findByRole("button", { name: "Check quality" }));
    expect(datasets.checkQuality).toHaveBeenCalledWith("d1");
    expect(await screen.findByRole("meter", { name: "Uniqueness" })).toBeInTheDocument();
  });

  it("uploads the chosen file with the header setting", async () => {
    vi.mocked(datasets.uploadDataset).mockResolvedValue(sales);
    const user = renderAt("/datasets");
    await user.selectOptions(screen.getByLabelText("First row has column names"), "no");
    const file = new File(["a\n1\n"], "sales.csv", { type: "text/csv" });
    await user.upload(screen.getByLabelText("Choose a dataset file"), file);
    expect(datasets.uploadDataset).toHaveBeenCalledWith(file, "no", expect.any(Function));
    // Moves on to the new dataset.
    expect(await screen.findByRole("heading", { name: "sales.csv" })).toBeInTheDocument();
  });

  it("shows why a file was refused", async () => {
    vi.mocked(datasets.uploadDataset).mockRejectedValue(new Error("422"));
    vi.mocked(api.errorMessage).mockReturnValue("The file is empty.");
    const user = renderAt("/datasets");
    await user.upload(
      screen.getByLabelText("Choose a dataset file"),
      new File([""], "a.csv", { type: "text/csv" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("The file is empty.");
  });

  it("deletes only after confirmation", async () => {
    vi.mocked(datasets.deleteDataset).mockResolvedValue();
    const user = renderAt("/datasets/d1");
    await user.click(await screen.findByRole("button", { name: "Delete" }));
    await user.click(screen.getByRole("button", { name: "Keep it" }));
    expect(datasets.deleteDataset).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Delete" }));
    await user.click(screen.getByRole("button", { name: "Delete for good" }));
    expect(datasets.deleteDataset).toHaveBeenCalledWith("d1");
    expect(await screen.findByText(/Upload a file or choose/)).toBeInTheDocument();
  });

  it("switches worksheets", async () => {
    vi.mocked(datasets.getDataset).mockResolvedValue({
      ...sales,
      sheet_count: 2,
      sheets: [sheet, { ...sheet, position: 1, name: "Costs" }],
    });
    const user = renderAt("/datasets/d1");
    await user.click(await screen.findByRole("button", { name: "Costs" }));
    expect(datasets.getSchema).toHaveBeenLastCalledWith("d1", 1);
    expect(datasets.getPreview).toHaveBeenLastCalledWith("d1", 1);
  });

  it("searches after a pause in typing", async () => {
    const user = renderAt("/datasets");
    await user.type(screen.getByLabelText("Search datasets"), "churn");
    await vi.waitFor(() =>
      expect(datasets.listDatasets).toHaveBeenLastCalledWith({
        search: "churn",
        fileType: "",
        page: 1,
      }),
    );
  });
});
