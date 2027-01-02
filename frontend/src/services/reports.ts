import axios from "axios";
import type { ReportDetail, ReportFormat, ReportPage, ReportSummary } from "../types/reports";
import { api } from "./api";

// A report on a whole dataset runs every agent, which takes a while for a large file.
const SLOW = 120_000;

export async function generateReport(
  request: { run_id: string } | { dataset_id: string; sheet: number; title?: string },
): Promise<ReportSummary> {
  return (await api.post<ReportSummary>("/api/reports/generate", request, { timeout: SLOW })).data;
}

export async function listReports(search: string, page: number): Promise<ReportPage> {
  const params = { search: search || undefined, page };
  return (await api.get<ReportPage>("/api/reports", { params })).data;
}

export async function getReport(id: string): Promise<ReportDetail> {
  return (await api.get<ReportDetail>(`/api/reports/${id}`)).data;
}

export async function deleteReport(id: string): Promise<void> {
  await api.delete(`/api/reports/${id}`);
}

/** Fetched as data, not followed as a link, so that a refusal is shown on the page. */
export async function downloadReport(id: string, format: ReportFormat): Promise<void> {
  try {
    const response = await api.get<Blob>(`/api/reports/${id}/download`, {
      params: { format },
      responseType: "blob",
      timeout: SLOW,
    });
    const named = /filename="([^"]+)"/.exec(String(response.headers["content-disposition"]));
    save(response.data, named?.[1] ?? `agentiq-report.${format}`);
  } catch (error) {
    // The server's explanation arrives as a file too. Read it back into an ordinary object.
    if (axios.isAxiosError(error) && error.response?.data instanceof Blob) {
      try {
        error.response.data = JSON.parse(await error.response.data.text());
      } catch {
        error.response.data = undefined;
      }
    }
    throw error;
  }
}

function save(file: Blob, name: string): void {
  const url = URL.createObjectURL(file);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
