"""The report agent's work: gather checked results into one document."""

from app.agents import catalog
from app.reports import visualize
from app.schemas.agents import Step, TaskResult
from app.schemas.reports import Block, Figure, Kpi, Part, ReportContent

MAX_SUMMARY = 8


def charts(results: list[TaskResult], rows: int, quality_score: float | None) -> dict:
    """What the visualization agent decides: a figure per chart, and the key figures."""
    return {
        "figures": [
            {
                "main": visualize.figure(r.result.title, r.result.chart),
                "parts": [visualize.figure(s.title, s.chart) for s in r.result.sections],
            }
            for r in results
        ],
        "kpis": visualize.key_figures([r.result for r in results], rows, quality_score),
    }


def _recommendations(results: list[TaskResult]) -> list[str]:
    found: list[str] = []
    for item in results:
        result = item.result
        if result.tool == "recommend":
            labels = [c.label for c in result.table.columns]
            for row in result.table.rows:
                value = dict(zip(labels, row))
                found.append(
                    f"{value['Action']}. {value['What was seen']} {value['What it could be worth']}"
                    f" (confidence: {value['Confidence']})"
                )
    return found


def _headlines(answer: list[str], results: list[TaskResult]) -> list[str]:
    """A long answer repeats every section, so keep one line for each."""
    if len(answer) <= MAX_SUMMARY:
        return answer
    found = {line for item in results for line in item.result.findings}
    headlines = [
        item.result.findings[0]
        for item in results
        if item.result.tool != "recommend"  # these have their own section
    ]
    # Notes before the first finding ("there was no fall") and after the last one matter too.
    lead = []
    for line in answer:
        if line in found:
            break
        lead.append(line)
    tail = [answer[-1]] if answer[-1] not in found and answer[-1] not in lead else []
    return _unique(lead + headlines + tail)


def _unique(lines: list[str]) -> list[str]:
    return list(dict.fromkeys(line for line in lines if line))


def assemble(
    *,
    title: str,
    question: str,
    dataset_name: str,
    sheet_name: str,
    rows: int,
    columns: int,
    quality: dict,
    planned_by: str,
    results: list[TaskResult],
    chosen: dict,
    summary: list[str],
    narrative: str | None,
    plan: dict,
    warnings: list[str],
    steps: list[Step],
) -> ReportContent:
    titles = {a.name: a.title for a in catalog.agents()}
    blocks = []
    for item, drawn in zip(results, chosen["figures"]):
        result = item.result
        main: Figure | None = drawn["main"]
        blocks.append(
            Block(
                title=result.title,
                agent=item.agent,
                findings=result.findings,
                table=result.table,
                figure=main,
                parts=[
                    Part(title=section.title, table=section.table, figure=picture)
                    for section, picture in zip(result.sections, drawn["parts"])
                ],
                rows_used=result.rows_used,
                rows_total=result.rows_total,
            )
        )
    kpis: list[Kpi] = chosen["kpis"]
    limitations = [note for item in results for note in item.result.notes]
    limitations += plan.get("notes", []) + warnings
    limitations.append(
        "Patterns and differences found here are associations. They do not prove a cause."
    )
    return ReportContent(
        title=title,
        question=question,
        dataset_name=dataset_name,
        sheet_name=sheet_name,
        rows=rows,
        columns=columns,
        quality_score=quality.get("score"),
        quality_findings=quality.get("issues", []),
        planned_by=planned_by,
        kpis=kpis,
        summary=_headlines(summary, results),
        narrative=narrative,
        recommendations=_recommendations(results),
        blocks=blocks,
        assumptions=plan.get("assumptions", []),
        limitations=_unique(limitations),
        method=[f"{titles[s.agent]}: {s.task} ({s.status})" for s in steps],
    )
