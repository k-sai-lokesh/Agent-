export interface Activity {
  kind: "upload" | "question" | "model" | "document" | "report";
  title: string;
  detail: string;
  at: string;
  dataset_id: string | null;
  sheet: number;
  run_id: string | null;
  report_id: string | null;
}

export interface Dashboard {
  totals: {
    datasets: number;
    rows: number;
    questions: number;
    models: number;
    documents: number;
    reports: number;
  };
  quality: {
    average: number | null;
    checked: number;
    lowest: { dataset_id: string; name: string; score: number }[];
  };
  activity: Activity[];
  usage: { date: string; questions: number }[];
  outcomes: Partial<Record<string, number>>;
}
