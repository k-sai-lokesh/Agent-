import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { errorMessage } from "../services/api";
import { getDataset, listDatasets } from "../services/datasets";

export const select =
  "rounded-md border border-slate-300 bg-white px-2 py-1 text-sm dark:border-indigo-400/30 dark:bg-[#0b1440]";
const NEWEST = 50;

/** The "which dataset?" list used by the pages that work on one. */
export function DatasetPicker({
  selected,
  onSelect,
}: {
  selected: string | undefined;
  onSelect: (id: string) => void;
}) {
  const filters = { search: "", fileType: "" as const, page: 1, pageSize: NEWEST };
  const list = useQuery({
    queryKey: ["datasets", "list", filters],
    queryFn: () => listDatasets(filters),
  });
  // A dataset older than the newest ones can still be opened from the Datasets page.
  const current = useQuery({
    queryKey: ["datasets", selected, "detail"],
    queryFn: () => getDataset(selected!),
    enabled: selected !== undefined,
  });
  const options = [...(list.data?.items ?? [])];
  if (current.data && !options.some((d) => d.id === current.data.id)) options.push(current.data);

  if (list.isError) {
    return (
      <p role="alert" className="text-sm text-red-600 dark:text-red-400">
        {errorMessage(list.error)}
      </p>
    );
  }
  if (list.data?.total === 0) {
    return (
      <p className="text-sm">
        You have no datasets yet.{" "}
        <Link to="/datasets" className="text-blue-600 underline dark:text-cyan-400">
          Upload one first.
        </Link>
      </p>
    );
  }
  return (
    <>
      <label className="flex flex-wrap items-center gap-2 text-sm">
        Dataset
        <select
          className={`${select} max-w-full min-w-0`}
          value={selected ?? ""}
          onChange={(event) => onSelect(event.target.value)}
        >
          <option value="">Choose a dataset</option>
          {options.map((dataset) => (
            <option key={dataset.id} value={dataset.id}>
              {dataset.name}
            </option>
          ))}
        </select>
      </label>
      {list.data && list.data.total > NEWEST && (
        <p className="text-xs text-slate-500">
          The list shows your {NEWEST} newest. Open an older one from the Datasets page.
        </p>
      )}
    </>
  );
}

/** Shown only for files with more than one worksheet. */
export function SheetPicker({
  datasetId,
  sheet,
  onSelect,
}: {
  datasetId: string;
  sheet: number;
  onSelect: (sheet: number) => void;
}) {
  const detail = useQuery({
    queryKey: ["datasets", datasetId, "detail"],
    queryFn: () => getDataset(datasetId),
  });
  if (!detail.data || detail.data.sheets.length < 2) return null;
  return (
    <label className="flex items-center gap-2 text-sm">
      Worksheet
      <select
        className={select}
        value={sheet}
        onChange={(event) => onSelect(Number(event.target.value))}
      >
        {detail.data.sheets.map((s) => (
          <option key={s.position} value={s.position}>
            {s.name}
          </option>
        ))}
      </select>
    </label>
  );
}
