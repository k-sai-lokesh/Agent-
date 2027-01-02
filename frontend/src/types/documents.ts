export interface DocumentInfo {
  id: string;
  filename: string;
  file_type: string;
  size_bytes: number;
  page_count: number | null;
  chunk_count: number;
  allow_ai: boolean;
  embedding_model: string | null;
  created_at: string;
}

export interface Passage {
  document_id: string;
  document: string;
  page: number | null;
  text: string;
  score: number;
}

export interface SearchResult {
  method: "meaning" | "keywords";
  documents: number;
  passages: Passage[];
  note: string | null;
}
