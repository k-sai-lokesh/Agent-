import type { ColumnInfo } from "./datasets";

/** The levels a tool can be run at from the Analyze page. */
export type Level = "descriptive" | "diagnostic" | "predictive" | "prescriptive";
export type Cell = string | number | null;

export interface FieldInfo {
  name: string;
  label: string;
  type: "column" | "columns" | "choice" | "number" | "flag";
  kinds: ColumnInfo["kind"][];
  choices: { value: string; label: string }[];
  default: unknown;
  required: boolean;
}

export interface ToolInfo {
  name: string;
  title: string;
  description: string;
  level: Level;
  fields: FieldInfo[];
}

export interface TableColumn {
  label: string;
  format: "text" | "number" | "integer" | "percent" | "p_value";
}

export interface Chart {
  type: "bar" | "line" | "matrix";
  labels: string[];
  series: { name: string; values: (number | null)[] }[];
}

export interface Table {
  columns: TableColumn[];
  rows: Cell[][];
}

export interface Section {
  title: string;
  table: Table | null;
  chart: Chart | null;
}

export interface ToolResult {
  tool: string;
  title: string;
  level: Level | "research";
  findings: string[];
  table: Table;
  chart: Chart | null;
  sections?: Section[];
  notes: string[];
  rows_used: number;
  rows_total: number;
}

export interface RunRequest {
  dataset_id: string;
  sheet: number;
  tool: string;
  params: Record<string, unknown>;
}
