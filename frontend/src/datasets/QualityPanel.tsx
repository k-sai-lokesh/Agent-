import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import Panel from "../components/visual/Panel";
import { errorMessage } from "../services/api";
import { checkQuality } from "../services/datasets";
import type { Issue, QualityReport, SheetQuality } from "../types/datasets";
import { count } from "./format";

// Read as "1 of 15 cells missing", which stays correct for any number.
const problemName = {
  completeness: "cells missing",
  uniqueness: "rows repeated",
  validity: "filled cells of the wrong type",
  consistency: "filled cells spelled inconsistently",
} as const;

// A symbol and a word, so severity never depends on colour alone.
const severity: Record<Issue["severity"], [string, string, string]> = {
  high: ["▲", "High", "text-red-600 dark:text-red-400"],
  medium: ["◆", "Medium", "text-amber-700 dark:text-amber-400"],
  low: ["●", "Low", "text-slate-600 dark:text-slate-300"],
  info: ["○", "Note", "text-slate-500"],
};

const SHOWN = 8;

/** A still bar: these are real results, so nothing moves. */
function Meter({ label, value }: { label: string; value: number }) {
  return (
    <div
      role="meter"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={value}
      className="h-2 overflow-hidden rounded-full bg-blue-600/15 dark:bg-cyan-400/15"
    >
      <div className="h-full rounded-r bg-blue-600 dark:bg-cyan-400" style={{ width: `${value}%` }} />
    </div>
  );
}

function Report({ sheet, fileScore }: { sheet: SheetQuality; fileScore: number | null }) {
  const [all, setAll] = useState(false);
  const issues = all ? sheet.issues : sheet.issues.slice(0, SHOWN);
  return (
    <>
      <div className="flex flex-wrap items-start gap-x-8 gap-y-3">
        <div>
          <p className="text-4xl font-semibold">{sheet.score}</p>
          <p className="text-xs text-slate-500">out of 100</p>
          {fileScore !== null && <p className="mt-1 text-xs">Whole file: {fileScore}</p>}
        </div>
        <ul className="grid min-w-60 flex-1 gap-2">
          {sheet.dimensions.map((dimension) => (
            <li key={dimension.key}>
              <div className="flex justify-between gap-2 text-sm">
                <span>{dimension.label}</span>
                <span>{dimension.score}%</span>
              </div>
              <Meter label={dimension.label} value={dimension.score} />
              <p className="text-xs text-slate-500">
                {count(dimension.problems)} of {count(dimension.checked)}{" "}
                {problemName[dimension.key]}
              </p>
            </li>
          ))}
        </ul>
      </div>

      <details className="mt-3 text-sm">
        <summary className="cursor-pointer">How is this score calculated?</summary>
        <p className="mt-1">
          Each percentage is the share of data that passes one check. The score multiplies them:
          100 × {sheet.dimensions.map((d) => `${d.score}%`).join(" × ")}, using the exact counts
          and rounding down, so 100 means no problem was found.
        </p>
        <p className="mt-1 text-slate-500">
          Unusual values are listed but not scored, because they are often correct. The score
          cannot tell whether a well-formed value is true.
        </p>
      </details>

      <h3 className="mt-3 text-sm font-medium">Findings</h3>
      {sheet.issues.length === 0 && <p className="text-sm">No problems found by these checks.</p>}
      <ul className="mt-1 space-y-1 text-sm">
        {issues.map((issue, index) => {
          const [symbol, word, colour] = severity[issue.severity];
          return (
            <li key={index} className="flex gap-2">
              <span className={`w-20 shrink-0 ${colour}`}>
                <span aria-hidden="true">{symbol} </span>
                {word}
              </span>
              <span className="min-w-0 break-words">
                {issue.column && <strong className="font-medium">{issue.column}: </strong>}
                {issue.message}
              </span>
            </li>
          );
        })}
      </ul>
      {sheet.issues.length > SHOWN && (
        <button type="button" onClick={() => setAll(!all)} className="mt-1 text-sm underline">
          {all ? "Show fewer" : `Show all ${sheet.issues.length}`}
        </button>
      )}
    </>
  );
}

export default function QualityPanel({
  id,
  sheet,
  report,
}: {
  id: string;
  sheet: number;
  report: QualityReport | null;
}) {
  const client = useQueryClient();
  const check = useMutation({
    mutationFn: () => checkQuality(id),
    onSuccess: async (fresh) => {
      client.setQueryData(["datasets", id, "quality"], fresh);
      await client.invalidateQueries({ queryKey: ["datasets", "list"] });
    },
  });
  const current = report?.sheets[sheet];

  return (
    <Panel title="Data quality" className="min-w-0">
      {current ? (
        <Report
          key={sheet}
          sheet={current}
          fileScore={report.sheets.length > 1 ? report.score : null}
        />
      ) : (
        <>
          <p className="text-sm">This dataset has not been checked yet.</p>
          <button
            type="button"
            onClick={() => check.mutate()}
            disabled={check.isPending}
            className="mt-2 rounded-md bg-blue-600 px-3 py-1.5 text-sm text-white"
          >
            {check.isPending ? "Checking…" : "Check quality"}
          </button>
        </>
      )}
      {check.isError && (
        <p role="alert" className="mt-2 text-sm text-red-600 dark:text-red-400">
          {errorMessage(check.error)}
        </p>
      )}
    </Panel>
  );
}
