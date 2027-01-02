import type { ToolResult } from "./analytics";

export type StepStatus = "completed" | "failed" | "skipped";
export type RunStatus = "completed" | "partial" | "failed" | "unclear" | "not_available";

export interface AgentInfo {
  name: string;
  title: string;
  description: string;
  available: boolean;
  phase: number;
}

export interface LlmInfo {
  available: boolean;
  model: string | null;
}

export interface Step {
  agent: string;
  task: string;
  status: StepStatus;
  started_at: string;
  duration_ms: number;
  attempts: number;
  summary: string;
  error: string | null;
}

export interface ExecutionSummary {
  id: string;
  dataset_id: string;
  sheet: number;
  question: string;
  status: RunStatus;
  created_at: string;
  duration_ms: number;
}

export interface Execution extends ExecutionSummary {
  mode: "rules" | "gemini";
  answer: string[];
  narrative?: string | null;
  plan: {
    tasks: { agent: string; tool: string; title: string; reason: string }[];
    assumptions: string[];
    notes: string[];
  };
  steps: Step[];
  results: { agent: string; task: string; result: ToolResult }[];
  warnings: string[];
  suggestions: string[];
}

export interface ExecutionPage {
  items: ExecutionSummary[];
  total: number;
  page: number;
  page_size: number;
}
