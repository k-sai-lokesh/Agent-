import type { RunRequest, ToolInfo, ToolResult } from "../types/analytics";
import { api } from "./api";

export async function listTools(): Promise<ToolInfo[]> {
  return (await api.get<ToolInfo[]>("/api/analytics/tools")).data;
}

export async function runTool(request: RunRequest): Promise<ToolResult> {
  // A large file has to be read before it can be analysed.
  return (await api.post<ToolResult>("/api/analytics/run", request, { timeout: 120_000 })).data;
}
