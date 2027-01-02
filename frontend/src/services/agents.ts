import type { AgentInfo, Execution, ExecutionPage, LlmInfo } from "../types/agents";
import { api } from "./api";

export async function listAgents(): Promise<AgentInfo[]> {
  return (await api.get<AgentInfo[]>("/api/agents")).data;
}

export async function getLlm(): Promise<LlmInfo> {
  return (await api.get<LlmInfo>("/api/agents/llm")).data;
}

export async function getSuggestions(datasetId: string, sheet: number): Promise<string[]> {
  const params = { dataset_id: datasetId, sheet };
  return (await api.get<string[]>("/api/agents/suggestions", { params })).data;
}

export async function askQuestion(request: {
  dataset_id: string;
  sheet: number;
  question: string;
  use_gemini: boolean;
}): Promise<Execution> {
  // A large file has to be read before it can be analysed.
  const response = await api.post<Execution>("/api/agents/execute", request, { timeout: 120_000 });
  return response.data;
}

export async function listExecutions(datasetId: string): Promise<ExecutionPage> {
  const params = { dataset_id: datasetId };
  return (await api.get<ExecutionPage>("/api/agents/executions", { params })).data;
}

export async function getExecution(id: string): Promise<Execution> {
  return (await api.get<Execution>(`/api/agents/executions/${id}`)).data;
}
