import type { ToolResult } from "./analytics";

export interface Target {
  column: string;
  task: "regression" | "classification";
  reason: string;
  suggested: boolean;
  yes_no: boolean;
}

export interface ModelSummary {
  id: string;
  dataset_id: string;
  sheet: number;
  kind: "predict" | "forecast";
  target: string;
  algorithm: string;
  rows_used: number;
  created_at: string;
}

export interface SavedModel extends ModelSummary {
  result: ToolResult;
}

export interface ModelPage {
  items: ModelSummary[];
  total: number;
  page: number;
  page_size: number;
}

export interface TrainRequest {
  dataset_id: string;
  sheet: number;
  params: Record<string, unknown>;
}
