import type {
  AgentInfo,
  AgentStatus,
  Execution,
  ExecutionPage,
  LlmInfo,
  Progress,
  Step,
} from "../types/agents";
import { api } from "./api";
import { postStream, ServerError } from "./stream";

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

export async function getAgentStatus(): Promise<AgentStatus[]> {
  return (await api.get<AgentStatus[]>("/api/agents/status")).data;
}

/** Run a question, telling `onProgress` what the agents are doing while it runs. */
export async function askQuestion(
  request: { dataset_id: string; sheet: number; question: string; use_gemini: boolean },
  onProgress: (progress: Progress) => void = () => {},
): Promise<Execution> {
  let run: Execution | undefined;
  await postStream("/api/agents/execute/stream", request, (event, data) => {
    if (event === "done") run = data as Execution;
    else if (event === "step") onProgress({ type: "step", step: data as Step });
    else if (event === "working") {
      onProgress({ type: "working", agent: (data as { agent: string }).agent });
    } else if (event === "error") {
      throw new ServerError(500, (data as { detail: string }).detail);
    }
  });
  if (!run) {
    throw new ServerError(
      0,
      "The connection was lost. Look under Earlier questions before asking again.",
    );
  }
  return run;
}

export async function listExecutions(datasetId: string): Promise<ExecutionPage> {
  const params = { dataset_id: datasetId };
  return (await api.get<ExecutionPage>("/api/agents/executions", { params })).data;
}

export async function getExecution(id: string): Promise<Execution> {
  return (await api.get<Execution>(`/api/agents/executions/${id}`)).data;
}
