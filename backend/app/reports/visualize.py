"""The visualization agent's work: how each result is drawn, and which figures stand out.

Nothing is computed afresh. Every value is copied from a tool's result.
"""

from app.analytics.common import fmt
from app.schemas.analytics import Chart, ToolResult
from app.schemas.reports import Figure, Kpi

MAX_BARS = 20
MAX_POINTS = 120
MAX_KPIS = 6
WORTH_NAMING = 0.3  # a weaker correlation is not a key figure


def figure(title: str, chart: Chart | None) -> Figure | None:
    if not chart or not chart.labels or not chart.series:
        return None
    labels, series, note = chart.labels, chart.series, ""
    if chart.type == "matrix":
        style = "matrix"
    elif chart.type == "line":
        style = "line"
        if len(labels) > MAX_POINTS:
            note = f"The latest {MAX_POINTS} of {len(labels)} points are drawn."
            labels = labels[-MAX_POINTS:]
            series = [s.model_copy(update={"values": s.values[-MAX_POINTS:]}) for s in series]
    else:
        # Long or many names are only readable beside horizontal bars.
        style = "hbar" if len(labels) > 6 or max(map(len, labels)) > 12 else "bar"
        if len(labels) > MAX_BARS:
            note = f"The first {MAX_BARS} of {len(labels)} bars are drawn."
            labels = labels[:MAX_BARS]
            series = [s.model_copy(update={"values": s.values[:MAX_BARS]}) for s in series]
    # A lone series has no legend, so the title has to say what is drawn.
    if len(series) == 1 and series[0].name.lower() not in title.lower():
        title = f"{title} ({series[0].name.lower()})"
    return Figure(title=title, style=style, labels=labels, series=series, note=note)


def _kpi(result: ToolResult) -> Kpi | None:
    rows = result.table.rows
    if not rows:
        return None
    labels = [c.label for c in result.table.columns]
    first = rows[0]
    if result.tool == "trend" and len(labels) > 1:
        latest = dict(zip(labels, rows[-1]))
        value = rows[-1][1]
        change = latest.get("Change")
        note = f"{rows[-1][0]}"
        if isinstance(change, int | float):
            note += f", {change:+.1f}% on the period before"
        return Kpi(label=f"Latest {labels[1].lower()}", value=fmt(value), note=note)
    if result.tool == "forecast" and len(first) >= 4:
        return Kpi(
            label="Next forecast",
            value=fmt(first[1]),
            note=f"{first[0]}, likely {fmt(first[2])} to {fmt(first[3])}",
        )
    if result.tool == "group_by" and result.findings:
        word = result.findings[0].split(" ")[0]
        if word in ("Highest", "Lowest"):
            return Kpi(
                label=f"{word} {labels[0]}",
                value=str(first[0]),
                note=f"{labels[1]}: {fmt(first[1])}",
            )
    if result.tool == "correlation" and len(first) >= 3 and abs(first[2]) >= WORTH_NAMING:
        return Kpi(
            label="Strongest link",
            value=f"r = {first[2]:+.2f}",
            note=f"{first[0]} and {first[1]}; not proof of cause",
        )
    return None


def key_figures(results: list[ToolResult], rows: int, quality_score: float | None) -> list[Kpi]:
    found = [Kpi(label="Rows", value=f"{rows:,}")]
    if quality_score is not None:
        found.append(Kpi(label="Data quality", value=f"{quality_score:g} / 100"))
    for result in results:
        kpi = _kpi(result)
        if kpi and all(k.label != kpi.label for k in found):
            found.append(kpi)
    return found[:MAX_KPIS]
