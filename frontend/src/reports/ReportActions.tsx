import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { errorMessage } from "../services/api";
import { deleteReport, downloadReport } from "../services/reports";
import type { ReportFormat, ReportSummary } from "../types/reports";

const button =
  "rounded-md border border-slate-300 px-3 py-1 text-sm disabled:opacity-50 dark:border-indigo-400/30";
const formats: [ReportFormat, string][] = [
  ["pdf", "PDF"],
  ["xlsx", "Excel"],
  ["csv", "CSV"],
  ["json", "JSON"],
];

/** Download in each format, and delete after a second click. */
export default function ReportActions({
  report,
  onDeleted,
}: {
  report: Pick<ReportSummary, "id" | "title">;
  onDeleted?: () => void;
}) {
  const client = useQueryClient();
  const [confirming, setConfirming] = useState(false);
  const download = useMutation({
    mutationFn: (format: ReportFormat) => downloadReport(report.id, format),
  });
  const remove = useMutation({
    mutationFn: () => deleteReport(report.id),
    onSuccess: async () => {
      onDeleted?.();
      client.removeQueries({ queryKey: ["reports", "one", report.id] });
      await client.invalidateQueries({ queryKey: ["reports"] });
      await client.invalidateQueries({ queryKey: ["executions"] }); // answers linked to it
    },
  });

  return (
    <div>
      <div role="group" aria-label={`Actions for ${report.title}`} className="flex flex-wrap gap-2">
        {formats.map(([format, label]) => (
          <button
            key={format}
            type="button"
            className={button}
            disabled={download.isPending}
            onClick={() => download.mutate(format)}
          >
            {download.isPending && download.variables === format ? "Preparing…" : label}
          </button>
        ))}
        {confirming ? (
          <>
            <button
              type="button"
              disabled={remove.isPending}
              onClick={() => remove.mutate()}
              className="rounded-md bg-red-600 px-3 py-1 text-sm text-white disabled:opacity-50"
            >
              Delete it
            </button>
            <button type="button" className={button} onClick={() => setConfirming(false)}>
              Keep
            </button>
          </>
        ) : (
          <button type="button" className={button} onClick={() => setConfirming(true)}>
            Delete
          </button>
        )}
      </div>
      {(download.isError || remove.isError) && (
        <p role="alert" className="mt-1 text-sm text-red-600 dark:text-red-400">
          {errorMessage(download.error ?? remove.error)}
        </p>
      )}
    </div>
  );
}
