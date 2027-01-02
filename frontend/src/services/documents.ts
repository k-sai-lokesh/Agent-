import type { DocumentInfo, SearchResult } from "../types/documents";
import { api } from "./api";

// Preparing a long document for search by meaning takes several calls to Google.
const SLOW = 180_000;

export async function listDocuments(): Promise<DocumentInfo[]> {
  return (await api.get<DocumentInfo[]>("/api/documents")).data;
}

export async function uploadDocument(request: {
  file: File;
  useGemini: boolean;
}): Promise<{ document: DocumentInfo; warning: string | null }> {
  const form = new FormData();
  form.append("file", request.file);
  form.append("use_gemini", String(request.useGemini));
  const response = await api.post<{ document: DocumentInfo; warning: string | null }>(
    "/api/documents/upload",
    form,
    { timeout: SLOW },
  );
  return response.data;
}

export async function deleteDocument(id: string): Promise<void> {
  await api.delete(`/api/documents/${id}`);
}

export async function searchDocuments(request: {
  query: string;
  use_gemini: boolean;
}): Promise<SearchResult> {
  const response = await api.post<SearchResult>("/api/documents/search", request, {
    timeout: 60_000,
  });
  return response.data;
}
