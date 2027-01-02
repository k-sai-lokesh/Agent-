import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router";
import Panel from "../components/visual/Panel";
import { DatasetPicker, SheetPicker } from "../datasets/DatasetPicker";
import ReportActions from "../reports/ReportActions";
import ReportView from "../reports/ReportView";
import { errorMessage } from "../services/api";
import { generateReport, getReport, listReports } from "../services/reports";

const field =
  "min-w-0 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-indigo-400/30 dark:bg-[#0b1440]";
const secondary =
  "rounded-md border border-slate-300 px-3 py-1 text-sm disabled:opacity-50 dark:border-indigo-400/30";

function Problem({ error }: { error: unknown }) {
  return (
    <p role="alert" className="text-sm text-red-600 dark:text-red-400">
      {errorMessage(error)}
    </p>
  );
}

function NewReport() {
  const navigate = useNavigate();
  const client = useQueryClient();
  const [datasetId, setDatasetId] = useState<string>();
  const [sheet, setSheet] = useState(0);
  const [title, setTitle] = useState("");
  const make = useMutation({
    mutationFn: generateReport,
    onSuccess: async (report) => {
      await client.invalidateQueries({ queryKey: ["reports"] });
      navigate(`/reports/${report.id}`);
    },
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (datasetId) {
      make.mutate({ dataset_id: datasetId, sheet, title: title.trim() || undefined });
    }
  };

  return (
    <Panel title="New report">
      <p className="mb-3 text-sm text-slate-500">
        A full report on one dataset: an overview, trends, rankings, relationships, unusual
        values, a forecast and recommendations, where its columns allow. For a report on one
        question, ask it on the Ask page and choose “Make a report”.
      </p>
      <form onSubmit={submit} className="grid justify-items-start gap-2">
        <DatasetPicker
          selected={datasetId}
          onSelect={(id) => {
            setDatasetId(id || undefined);
            setSheet(0);
          }}
        />
        {datasetId && <SheetPicker datasetId={datasetId} sheet={sheet} onSelect={setSheet} />}
        <input
          aria-label="Report title"
          value={title}
          maxLength={200}
          onChange={(event) => setTitle(event.target.value)}
          placeholder="Title (optional)"
          className={`${field} w-full max-w-md`}
        />
        <button
          type="submit"
          disabled={!datasetId || make.isPending}
          className="rounded-md bg-blue-600 px-4 py-2 text-sm text-white disabled:opacity-50"
        >
          {make.isPending ? "The agents are working…" : "Make the report"}
        </button>
      </form>
      {make.isError && <Problem error={make.error} />}
    </Panel>
  );
}

function ReportList() {
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const reports = useQuery({
    queryKey: ["reports", "list", search, page],
    queryFn: () => listReports(search.trim(), page),
    placeholderData: keepPreviousData, // no flicker while typing
  });
  const data = reports.data;
  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  return (
    <Panel title="Your reports">
      <input
        aria-label="Search reports"
        value={search}
        maxLength={100}
        onChange={(event) => {
          setSearch(event.target.value);
          setPage(1);
        }}
        placeholder="Search by title or dataset"
        className={`${field} w-full max-w-md`}
      />
      {reports.isPending && <p className="mt-2 text-sm">Loading…</p>}
      {reports.isError && <Problem error={reports.error} />}
      {data?.total === 0 && (
        <p className="mt-2 text-sm text-slate-500">
          {search.trim() ? "Nothing matched." : "No reports yet."}
        </p>
      )}
      <ul className="mt-2">
        {data?.items.map((report) => (
          <li
            key={report.id}
            className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 py-2 dark:border-indigo-400/15"
          >
            <div className="min-w-0">
              <Link to={`/reports/${report.id}`} className="text-sm font-medium break-words underline">
                {report.title}
              </Link>
              <p className="text-xs text-slate-500">
                {report.dataset_name} · {new Date(report.created_at).toLocaleString()}
              </p>
            </div>
            <ReportActions report={report} onDeleted={() => setPage(1)} />
          </li>
        ))}
      </ul>
      {data && pages > 1 && (
        <div className="mt-3 flex items-center gap-2 text-sm">
          <button type="button" className={secondary} disabled={page <= 1} onClick={() => setPage(page - 1)}>
            Previous
          </button>
          <span>
            Page {page} of {pages}
          </span>
          <button type="button" className={secondary} disabled={page >= pages} onClick={() => setPage(page + 1)}>
            Next
          </button>
        </div>
      )}
    </Panel>
  );
}

function OneReport({ id }: { id: string }) {
  const navigate = useNavigate();
  const report = useQuery({
    queryKey: ["reports", "one", id],
    queryFn: () => getReport(id),
    staleTime: Infinity, // a saved report never changes
  });
  return (
    <>
      <Link to="/reports" className="text-sm text-blue-600 underline dark:text-cyan-400">
        All reports
      </Link>
      {report.isPending && <p className="text-sm">Loading…</p>}
      {report.isError && <Problem error={report.error} />}
      {report.data && (
        <>
          <h2 className="text-base font-semibold break-words">{report.data.title}</h2>
          <ReportActions report={report.data} onDeleted={() => navigate("/reports")} />
          <ReportView content={report.data.content} />
        </>
      )}
    </>
  );
}

export default function ReportsPage() {
  const { reportId } = useParams();
  return (
    <main data-mesh-anchor="0.3" className="mt-4 grid min-w-0 grid-cols-1 gap-3">
      <h1 className="text-lg font-semibold">Reports</h1>
      {reportId ? (
        <OneReport key={reportId} id={reportId} />
      ) : (
        <>
          <NewReport />
          <ReportList />
        </>
      )}
    </main>
  );
}
