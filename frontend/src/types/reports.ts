import type { Chart, Table } from "./analytics";

export type ReportFormat = "pdf" | "xlsx" | "csv" | "json";

export interface Figure {
  title: string;
  style: "line" | "bar" | "hbar" | "matrix";
  labels: string[];
  series: Chart["series"];
  note: string;
}

export interface ReportBlock {
  title: string;
  agent: string;
  findings: string[];
  table: Table;
  figure: Figure | null;
  parts: { title: string; table: Table | null; figure: Figure | null }[];
  rows_used: number;
  rows_total: number;
}

export interface ReportContent {
  title: string;
  question: string;
  dataset_name: string;
  sheet_name: string;
  rows: number;
  columns: number;
  quality_score: number | null;
  quality_findings: string[];
  planned_by: string;
  kpis: { label: string; value: string; note: string }[];
  summary: string[];
  narrative: string | null;
  recommendations: string[];
  blocks: ReportBlock[];
  assumptions: string[];
  limitations: string[];
  method: string[];
}

export interface ReportSummary {
  id: string;
  title: string;
  dataset_id: string;
  dataset_name: string;
  sheet: number;
  request_id: string | null;
  created_at: string;
}

export interface ReportDetail extends ReportSummary {
  content: ReportContent;
}

export interface ReportPage {
  items: ReportSummary[];
  total: number;
  page: number;
  page_size: number;
}
