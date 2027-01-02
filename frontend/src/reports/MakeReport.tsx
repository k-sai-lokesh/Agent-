import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router";
import { errorMessage } from "../services/api";
import { generateReport } from "../services/reports";
import type { Execution } from "../types/agents";

/** Under an answer: open its report, or make one from the results already computed. */
export default function MakeReport({ run }: { run: Execution }) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const make = useMutation({
    mutationFn: generateReport,
    onSuccess: async (report) => {
      await client.invalidateQueries({ queryKey: ["reports"] });
      // The answer now has two more steps and a report.
      await client.invalidateQueries({ queryKey: ["executions", run.id] });
      navigate(`/reports/${report.id}`);
    },
  });

  if (run.report_id) {
    return (
      <p className="mt-3 text-sm">
        <Link to={`/reports/${run.report_id}`} className="text-blue-600 underline dark:text-cyan-400">
          Open the report
        </Link>{" "}
        to read it or download it as PDF or Excel.
      </p>
    );
  }
  if (!run.results.length) return null;
  return (
    <div className="mt-3">
      <button
        type="button"
        disabled={make.isPending}
        onClick={() => make.mutate({ run_id: run.id })}
        className="rounded-md bg-blue-600 px-3 py-1.5 text-sm text-white disabled:opacity-50"
      >
        {make.isPending ? "Making the report…" : "Make a report"}
      </button>
      {make.isError && (
        <p role="alert" className="mt-1 text-sm text-red-600 dark:text-red-400">
          {errorMessage(make.error)}
        </p>
      )}
    </div>
  );
}
