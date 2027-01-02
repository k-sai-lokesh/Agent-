import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../services/api";
import * as datasets from "../services/datasets";
import * as reports from "../services/reports";
import ReportsPage from "../pages/ReportsPage";
import type { Execution } from "../types/agents";
import type { ReportDetail } from "../types/reports";
import MakeReport from "./MakeReport";

vi.mock("../services/api");
vi.mock("../services/datasets");
vi.mock("../services/reports");

const at = "2027-01-02T03:00:00Z";
const summary = {
  id: "p1",
  title: "Report on sales.csv",
  dataset_id: "d1",
  dataset_name: "sales.csv",
  sheet: 0,
  request_id: "r1",
  created_at: at,
};
const detail: ReportDetail = {
  ...summary,
  content: {
    title: summary.title,
    question: "Generate a complete report",
    dataset_name: "sales.csv",
    sheet_name: "data",
    rows: 2200,
    columns: 8,
    quality_score: 99.4,
    quality_findings: [],
    planned_by: "rules",
    kpis: [{ label: "Next forecast", value: "227,090", note: "2027-01" }],
    summary: ["Total revenue rose."],
    narrative: null,
    recommendations: ["Look at the South region."],
    blocks: [
      {
        title: "Total revenue by category",
        agent: "descriptive",
        findings: ["Electronics leads."],
        table: { columns: [{ label: "category", format: "text" }], rows: [["Electronics"]] },
        figure: {
          title: "Total revenue by category",
          style: "hbar",
          labels: ["Electronics"],
          series: [{ name: "Total revenue", values: [10] }],
          note: "",
        },
        parts: [],
        rows_used: 2200,
        rows_total: 2200,
      },
    ],
    assumptions: [],
    limitations: ["Associations do not prove a cause."],
    method: ["Descriptive analyst: Group and rank (completed)"],
  },
};
const run = { id: "r1", results: [{}], report_id: null } as unknown as Execution;

function renderAt(path: string, element = <ReportsPage />) {
  const client = new QueryClient();
  client.setDefaultOptions({ queries: { retry: false } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/reports/:reportId?" element={element} />
          <Route path="/ask" element={element} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(api.errorMessage).mockReturnValue("PDF files cannot be made on this computer.");
  vi.mocked(datasets.listDatasets).mockResolvedValue({
    items: [{ id: "d1", name: "sales.csv" } as never],
    total: 1,
    page: 1,
    page_size: 50,
  });
  vi.mocked(datasets.getDataset).mockResolvedValue({
    id: "d1",
    name: "sales.csv",
    sheets: [{ position: 0, name: "data" }],
  } as never);
  vi.mocked(reports.listReports).mockResolvedValue({
    items: [summary],
    total: 1,
    page: 1,
    page_size: 10,
  });
  vi.mocked(reports.getReport).mockResolvedValue(detail);
});

describe("reports page", () => {
  it("makes a report on a dataset and opens it", async () => {
    vi.mocked(reports.generateReport).mockResolvedValue(summary);
    const user = renderAt("/reports");
    const make = screen.getByRole("button", { name: "Make the report" });
    expect(make).toBeDisabled();
    await screen.findByRole("option", { name: "sales.csv" });
    await user.selectOptions(screen.getByRole("combobox", { name: "Dataset" }), "d1");
    await user.click(make);
    expect(vi.mocked(reports.generateReport).mock.calls[0]![0]).toEqual({
      dataset_id: "d1",
      sheet: 0,
      title: undefined,
    });
    // The preview shows the figures, each section and its chart.
    expect(await screen.findByText("227,090")).toBeInTheDocument();
    expect(screen.getByRole("figure", { name: "Chart: Total revenue by category" })).toBeInTheDocument();
    expect(screen.getByText("Look at the South region.")).toBeInTheDocument();
  });

  it("downloads in the chosen format and shows why when it cannot", async () => {
    vi.mocked(reports.downloadReport).mockRejectedValue(new Error("503"));
    const user = renderAt("/reports");
    const actions = await screen.findByRole("group", { name: "Actions for Report on sales.csv" });
    await user.click(within(actions).getByRole("button", { name: "PDF" }));
    expect(vi.mocked(reports.downloadReport).mock.calls[0]).toEqual(["p1", "pdf"]);
    expect(await screen.findByRole("alert")).toHaveTextContent("cannot be made");
  });

  it("deletes only after a second click, and searches", async () => {
    vi.mocked(reports.deleteReport).mockResolvedValue();
    const user = renderAt("/reports");
    await user.click(await screen.findByRole("button", { name: "Delete" }));
    expect(reports.deleteReport).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Delete it" }));
    expect(vi.mocked(reports.deleteReport).mock.calls[0]![0]).toBe("p1");
    await user.type(screen.getByRole("textbox", { name: "Search reports" }), "q4");
    expect(vi.mocked(reports.listReports)).toHaveBeenLastCalledWith("q4", 1);
  });
});

describe("a report from an answer", () => {
  it("is made from the saved run", async () => {
    vi.mocked(reports.generateReport).mockResolvedValue(summary);
    const user = renderAt("/ask", <MakeReport run={run} />);
    await user.click(screen.getByRole("button", { name: "Make a report" }));
    expect(vi.mocked(reports.generateReport).mock.calls[0]![0]).toEqual({ run_id: "r1" });
  });

  it("is linked when it already exists, and not offered without results", () => {
    renderAt("/ask", <MakeReport run={{ ...run, report_id: "p1" }} />);
    expect(screen.getByRole("link", { name: "Open the report" })).toHaveAttribute("href", "/reports/p1");
    renderAt("/ask", <MakeReport run={{ ...run, results: [] }} />);
    expect(screen.queryByRole("button", { name: "Make a report" })).not.toBeInTheDocument();
  });
});
