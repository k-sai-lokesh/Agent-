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
  quality_score: number | null;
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

export interface Dimension {
  key: "completeness" | "uniqueness" | "validity" | "consistency";
  label: string;
  score: number;
  problems: number;
  checked: number;
}

export interface Issue {
  severity: "high" | "medium" | "low" | "info";
  column: string | null;
  message: string;
}

export interface ColumnQuality {
  name: string;
  kind: ColumnInfo["kind"];
  score: number;
  missing_count: number;
  unique_count: number;
  invalid_count: number;
  inconsistent_count: number;
  outliers: { count: number; low: number; high: number } | null;
  stats: {
    min: number | null;
    max: number | null;
    mean: number | null;
    median: number | null;
    std: number | null;
  } | null;
  first_date: string | null;
  last_date: string | null;
  top_values: { value: string; count: number }[];
}

export interface SheetQuality {
  position: number;
  name: string;
  score: number;
  row_count: number;
  column_count: number;
  dimensions: Dimension[];
  issues: Issue[];
  columns: ColumnQuality[];
}

export interface QualityReport {
  score: number;
  sheets: SheetQuality[];
}
