import type {
  DatasetDetail,
  DatasetPage,
  FileType,
  HeaderMode,
  Preview,
  QualityReport,
  Schema,
} from "../types/datasets";
import { api } from "./api";

// Reading a large file takes longer than an ordinary request.
const SLOW = 120_000;

export interface ListFilters {
  search: string;
  fileType: FileType | "";
  page: number;
  pageSize?: number;
}

export async function listDatasets(filters: ListFilters): Promise<DatasetPage> {
  const params = {
    search: filters.search,
    file_type: filters.fileType || undefined,
    page: filters.page,
    page_size: filters.pageSize,
  };
  return (await api.get<DatasetPage>("/api/datasets", { params })).data;
}

export async function uploadDataset(
  file: File,
  header: HeaderMode,
  onProgress: (percent: number) => void,
): Promise<DatasetDetail> {
  const form = new FormData();
  form.append("file", file);
  form.append("header", header);
  const response = await api.post<DatasetDetail>("/api/datasets/upload", form, {
    timeout: SLOW,
    onUploadProgress: (event) => {
      if (event.total) onProgress(Math.round((event.loaded / event.total) * 100));
    },
  });
  return response.data;
}

export async function getDataset(id: string): Promise<DatasetDetail> {
  return (await api.get<DatasetDetail>(`/api/datasets/${id}`)).data;
}

export async function getSchema(id: string, sheet: number): Promise<Schema> {
  return (await api.get<Schema>(`/api/datasets/${id}/schema`, { params: { sheet } })).data;
}

export async function getPreview(id: string, sheet: number): Promise<Preview> {
  const response = await api.get<Preview>(`/api/datasets/${id}/preview`, {
    params: { sheet },
    timeout: SLOW,
  });
  return response.data;
}

/** null means the dataset has not been checked yet. */
export async function getQuality(id: string): Promise<QualityReport | null> {
  const response = await api.get<QualityReport>(`/api/datasets/${id}/quality`, {
    validateStatus: (status) => status === 200 || status === 404,
  });
  return response.status === 200 ? response.data : null;
}

export async function checkQuality(id: string): Promise<QualityReport> {
  const url = `/api/datasets/${id}/profile`;
  return (await api.post<QualityReport>(url, null, { timeout: SLOW })).data;
}

export async function deleteDataset(id: string): Promise<void> {
  await api.delete(`/api/datasets/${id}`);
}
