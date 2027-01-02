import ResultView from "../analytics/ResultView";
import Panel from "../components/visual/Panel";
import { count } from "../datasets/format";
import type { Chart, ToolResult } from "../types/analytics";
import type { Figure, ReportBlock, ReportContent } from "../types/reports";

// The screen has one bar chart, which is already horizontal.
const chart = (figure: Figure | null): Chart | null =>
  figure && {
    type: figure.style === "hbar" ? "bar" : figure.style,
    labels: figure.labels,
    series: figure.series,
  };

/** A section of a report is shown the same way as a result on the Ask page. */
function asResult(block: ReportBlock): ToolResult {
  return {
    tool: "",
    title: block.title,
    level: block.agent === "research" ? "research" : "descriptive",
    findings: block.findings,
    table: block.table,
    chart: chart(block.figure),
    sections: block.parts.map((part) => ({
      title: part.title,
      table: part.table,
      chart: chart(part.figure),
    })),
    notes: [], // gathered under Limitations
    rows_used: block.rows_used,
    rows_total: block.rows_total,
  };
}

function List({ title, items }: { title: string; items: string[] }) {
  if (!items.length) return null;
  return (
    <Panel title={title} className="min-w-0">
      <ul className="list-disc space-y-1 pl-5 text-sm">
        {items.map((item, index) => (
          <li key={index}>{item}</li>
        ))}
      </ul>
    </Panel>
  );
}

export default function ReportView({ content }: { content: ReportContent }) {
  return (
    <>
      <p className="text-xs text-slate-500">
        {content.dataset_name} ({content.sheet_name}) · {count(content.rows)} rows,{" "}
        {content.columns} columns · “{content.question}”, read by{" "}
        {content.planned_by === "gemini" ? "Gemini" : "the built-in rules"}
      </p>
      <dl aria-label="Key figures" className="grid grid-cols-2 gap-2 md:grid-cols-3">
        {content.kpis.map((kpi) => (
          <div
            key={kpi.label}
            className="rounded-xl border border-slate-200 bg-white/65 p-3 dark:border-indigo-400/20 dark:bg-[#0b1440]/60"
          >
            <dt className="text-xs text-slate-500">{kpi.label}</dt>
            <dd className="text-xl font-semibold break-words">{kpi.value}</dd>
            {kpi.note && <dd className="text-xs text-slate-500">{kpi.note}</dd>}
          </div>
        ))}
      </dl>

      <List title="Summary" items={content.summary} />
      {content.narrative && (
        <Panel title="Summary written by Gemini">
          <p className="text-sm">{content.narrative}</p>
          <p className="mt-2 text-xs text-slate-500">
            Its figures were checked against the results. The wording was not.
          </p>
        </Panel>
      )}
      <List title="Recommendations" items={content.recommendations} />
      <List title="Data quality findings" items={content.quality_findings} />
      {content.blocks.map((block, index) => (
        <ResultView key={index} result={asResult(block)} />
      ))}
      <List title="Choices made for you" items={content.assumptions} />
      <List title="Limitations" items={content.limitations} />
      <List title="How it was made" items={content.method} />
    </>
  );
}
