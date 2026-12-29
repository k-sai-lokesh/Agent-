export type FileType = "csv" | "tsv" | "xlsx" | "xls";
export type HeaderMode = "auto" | "yes" | "no";

export interface DatasetSummary {
  id: string;
  name: string;
  file_type: FileType;
  size_bytes: number;
  created_at: string;
  sheet_count: number;
  row_count: number;
  column_count: number;
}

export interface SheetInfo {
  position: number;
  name: string;
  row_count: number;
  column_count: number;
  duplicate_row_count: number;
  memory_bytes: number;
  header_detected: boolean;
  delimiter: string | null;
  encoding: string | null;
  warnings: string[];
}

export interface DatasetDetail extends DatasetSummary {
  sheets: SheetInfo[];
}

export interface DatasetPage {
  items: DatasetSummary[];
  total: number;
  page: number;
  page_size: number;
}

export interface ColumnInfo {
  position: number;
  name: string;
  kind: "numeric" | "date" | "boolean" | "categorical" | "text" | "empty";
  dtype: string;
  missing_count: number;
  unique_count: number;
}

export interface Schema {
  sheet: number;
  columns: ColumnInfo[];
}

export interface Preview {
  sheet: number;
  columns: string[];
  rows: (string | number | boolean | null)[][];
  total_rows: number;
}
