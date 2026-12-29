import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import Panel from "../components/visual/Panel";
import { errorMessage } from "../services/api";
import { listDatasets } from "../services/datasets";
import type { FileType } from "../types/datasets";
import { count } from "./format";

const field =
  "rounded-md border border-slate-300 bg-white px-2 py-1 text-sm dark:border-indigo-400/30 dark:bg-[#0b1440]";

export default function DatasetList({ selected }: { selected?: string }) {
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  const [fileType, setFileType] = useState<FileType | "">("");
  const [page, setPage] = useState(1);

  // Wait for a pause in typing before asking the server.
  useEffect(() => {
    const timer = setTimeout(() => {
      setSearch(typed);
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [typed]);

  const list = useQuery({
    queryKey: ["datasets", "list", { search, fileType, page }],
    queryFn: () => listDatasets({ search, fileType, page }),
    placeholderData: keepPreviousData,
  });
  const pages = list.data ? Math.max(1, Math.ceil(list.data.total / list.data.page_size)) : 1;

  // Deleting the last item of the last page would otherwise leave an empty page.
  useEffect(() => {
    if (list.data && page > pages) setPage(pages);
  }, [list.data, page, pages]);

  return (
    <Panel title="Your datasets">
      <div className="flex gap-2">
        <input
          type="search"
          aria-label="Search datasets"
          placeholder="Search by name"
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
          className={`${field} min-w-0 flex-1`}
        />
        <select
          aria-label="File type"
          value={fileType}
          onChange={(event) => {
            setFileType(event.target.value as FileType | "");
            setPage(1);
          }}
          className={field}
        >
          <option value="">All</option>
          <option value="csv">CSV</option>
          <option value="tsv">TSV</option>
          <option value="xlsx">XLSX</option>
          <option value="xls">XLS</option>
        </select>
      </div>

      {list.isPending && <p className="mt-3 text-sm">Loading…</p>}
      {list.isError && (
        <p role="alert" className="mt-3 text-sm">
          {errorMessage(list.error)}
        </p>
      )}
      {list.data?.total === 0 && (
        <p className="mt-3 text-sm text-slate-500">
          {search || fileType ? "Nothing matches." : "No datasets yet."}
        </p>
      )}
      <ul className="mt-2 space-y-1">
        {list.data?.items.map((dataset) => (
          <li key={dataset.id}>
            <Link
              to={`/datasets/${dataset.id}`}
              aria-current={dataset.id === selected ? "page" : undefined}
              className="block rounded-md border border-transparent px-2 py-1.5 text-sm aria-[current=page]:border-cyan-500/60 aria-[current=page]:bg-cyan-500/10 hover:bg-slate-500/10"
            >
              <span className="block truncate font-medium">{dataset.name}</span>
              <span className="text-xs text-slate-500">
                {dataset.sheet_count > 1
                  ? `${count(dataset.row_count)} rows in ${dataset.sheet_count} sheets`
                  : `${count(dataset.row_count)} rows, ${dataset.column_count} columns`}
                {dataset.quality_score !== null && ` · quality ${dataset.quality_score}`}
              </span>
            </Link>
          </li>
        ))}
      </ul>
      {pages > 1 && (
        <div className="mt-2 flex items-center justify-between text-sm">
          <button type="button" disabled={page === 1} onClick={() => setPage(page - 1)}>
            Previous
          </button>
          <span>
            Page {page} of {pages}
          </span>
          <button type="button" disabled={page >= pages} onClick={() => setPage(page + 1)}>
            Next
          </button>
        </div>
      )}
    </Panel>
  );
}
