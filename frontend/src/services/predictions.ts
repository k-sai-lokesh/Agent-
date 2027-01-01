import type { ModelPage, SavedModel, Target, TrainRequest } from "../types/predictions";
import { api } from "./api";

// Reading a large file and comparing several models takes a while.
const SLOW = { timeout: 180_000 };

export async function listTargets(datasetId: string, sheet: number): Promise<Target[]> {
  const params = { dataset_id: datasetId, sheet };
  return (await api.get<Target[]>("/api/predictions/targets", { params, ...SLOW })).data;
}

export async function trainModel(request: TrainRequest): Promise<SavedModel> {
  return (await api.post<SavedModel>("/api/predictions/train", request, SLOW)).data;
}

export async function makeForecast(request: TrainRequest): Promise<SavedModel> {
  return (await api.post<SavedModel>("/api/predictions/forecast", request, SLOW)).data;
}

export async function listModels(datasetId: string): Promise<ModelPage> {
  const params = { dataset_id: datasetId, page_size: 10 };
  return (await api.get<ModelPage>("/api/predictions/models", { params })).data;
}

export async function getModel(id: string): Promise<SavedModel> {
  return (await api.get<SavedModel>(`/api/predictions/models/${id}/evaluation`)).data;
}
