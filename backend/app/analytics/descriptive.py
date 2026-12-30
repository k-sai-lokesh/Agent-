"""What happened? Summaries, distributions, groups and trends."""

from typing import Literal

import numpy as np
import pandas as pd
from pydantic import Field

from app.analytics import periods
from app.analytics.common import (
    GROUP_KINDS,
    MISSING_LABEL,
    AnalysisError,
    Data,
    Params,
    aggregate_groups,
    clean,
    column_field,
    fmt,
    measure_name,
    measured,
    percent_change,
)
from app.schemas.analytics import Chart, ResultTable, Series, TableColumn, ToolResult

TOP_VALUES = 20
MAX_BINS = 30
Aggregate = Literal["sum", "mean", "median", "min", "max", "count"]


class NoParams(Params):
    pass


def summary(data: Data, _: NoParams) -> ToolResult:
    names = data.of_kind("numeric")
    if not names:
        raise AnalysisError("There are no number columns. Try the distribution tool instead.")
    rows = []
    for name in names:
        values = data.numbers(name).dropna()
        counts = values.value_counts()
        # A mode only means something when a value repeats.
        mode = counts[counts == counts.max()].index.min() if counts.max() > 1 else None
        with np.errstate(over="ignore", invalid="ignore"):
            rows.append(
                [name, len(values), len(data.frame) - len(values)]
                + [
                    clean(v)
                    for v in (
                        values.sum(),
                        values.mean(),
                        values.median(),
                        mode,
                        values.std(),
                        values.var(),
                        values.min(),
                        values.quantile(0.25),
                        values.quantile(0.75),
                        values.max(),
                    )
                ]
            )
    labels = ["Column", "Count", "Missing", "Sum", "Mean", "Median", "Mode"]
    labels += ["Std. deviation", "Variance", "Min", "25%", "75%", "Max"]
    formats = ["text", "integer", "integer"] + ["number"] * 10
    others = len(data.frame.columns) - len(names)
    return ToolResult(
        tool="summary",
        title="Summary of number columns",
        level="descriptive",
        findings=[
            f"{len(data.frame):,} rows and {len(data.frame.columns)} columns: "
            f"{len(names)} numeric and {others} other."
        ],
        table=ResultTable(
            columns=[TableColumn(label=a, format=b) for a, b in zip(labels, formats)], rows=rows
        ),
        notes=["Std. deviation and variance use the sample formula (divide by n - 1)."],
        rows_used=len(data.frame),
        rows_total=len(data.frame),
    )


class DistributionParams(Params):
    column: str = column_field("Column", *GROUP_KINDS)


def _histogram(values: np.ndarray) -> tuple[list[str], list[int]]:
    distinct = np.unique(values)
    if len(distinct) <= MAX_BINS:
        return [fmt(float(v)) for v in distinct], [int((values == v).sum()) for v in distinct]
    edges = np.histogram_bin_edges(values, bins="auto")
    if len(edges) - 1 > MAX_BINS:
        edges = np.histogram_bin_edges(values, bins=MAX_BINS)
    counts, edges = np.histogram(values, bins=edges)
    names = [f"{fmt(float(a))} to {fmt(float(b))}" for a, b in zip(edges, edges[1:])]
    return names, [int(c) for c in counts]


def distribution(data: Data, params: DistributionParams) -> ToolResult:
    name = params.column
    total = len(data.frame)
    notes: list[str] = []
    present = data.column(name, *GROUP_KINDS).notna()
    values = data.column(name, *GROUP_KINDS)[present]
    if values.empty:
        raise AnalysisError(f"Column '{name}' has no values.")

    if data.kinds[name] == "numeric":
        numbers = data.numbers(name).dropna().to_numpy()
        if not np.isfinite(numbers.max() - numbers.min()):
            raise AnalysisError("These numbers are too far apart to group into ranges.")
        labels, counts = _histogram(numbers)
        heading = "Value" if len(np.unique(numbers)) <= MAX_BINS else "Range"
        if heading == "Range":
            notes.append("Each range includes its lower edge; the last also includes its upper.")
    else:
        frequencies = data.labels(name)[present].value_counts()
        labels, counts = list(frequencies.index[:TOP_VALUES]), list(frequencies.iloc[:TOP_VALUES])
        heading = "Value"
        if len(frequencies) > TOP_VALUES:
            notes.append(f"Showing the {TOP_VALUES} most common of {len(frequencies):,} values.")

    if total > len(values):
        notes.append(f"{total - len(values):,} missing value(s) are left out.")
    top = int(np.argmax(counts))
    share = [clean(100 * c / len(values)) for c in counts]
    return ToolResult(
        tool="distribution",
        title=f"Distribution of {name}",
        level="descriptive",
        findings=[
            f"The most common {heading.lower()} is {labels[top]}: {int(counts[top]):,} rows "
            f"({share[top]:.1f}%)."
        ],
        table=ResultTable(
            columns=[
                TableColumn(label=heading),
                TableColumn(label="Rows", format="integer"),
                TableColumn(label="Share", format="percent"),
            ],
            rows=[[str(a), int(b), c] for a, b, c in zip(labels, counts, share)],
        ),
        chart=Chart(
            type="bar",
            labels=[str(a) for a in labels],
            series=[Series(name="Rows", values=[float(c) for c in counts])],
        ),
        notes=notes,
        rows_used=len(values),
        rows_total=total,
    )


class GroupParams(Params):
    group_by: str = column_field("Group by", *GROUP_KINDS)
    aggregate: Aggregate = Field("sum", title="Calculate")
    measure: str | None = column_field("Of column", "numeric", default=None)
    order: Literal["highest", "lowest"] = Field("highest", title="Show first")
    limit: int = Field(10, ge=1, le=50, title="How many groups")


def group_by(data: Data, params: GroupParams) -> ToolResult:
    groups = data.labels(params.group_by)
    values = measured(data, params.aggregate, params.measure)
    used = values.notna()
    if not used.any():
        raise AnalysisError("There are no values to measure.")
    grouped = values[used].groupby(groups[used], sort=True)
    results = aggregate_groups(grouped, params.aggregate).dropna()
    sizes = grouped.size()
    ranked = results.sort_values(ascending=params.order == "lowest", kind="stable")
    shown = ranked.head(params.limit)

    # A share of the total only makes sense when parts add up and none is negative.
    additive = params.aggregate in ("sum", "count") and bool((values[used] >= 0).all())
    total = float(results.sum()) if additive else 0.0
    name = measure_name(params.aggregate, params.measure)
    columns = [
        TableColumn(label=params.group_by),
        TableColumn(label=name, format="number"),
        TableColumn(label="Rows", format="integer"),
    ]
    rows = [[str(k), clean(v), int(sizes[k])] for k, v in shown.items()]
    if total > 0:
        columns.append(TableColumn(label="Share of total", format="percent"))
        for row in rows:
            row.append(clean(100 * row[1] / total) if row[1] is not None else None)

    end = "Lowest" if params.order == "lowest" else "Highest"
    first_key, first_value = str(shown.index[0]), clean(shown.iloc[0])
    share = f", {100 * first_value / total:.1f}% of the total" if total > 0 and first_value else ""
    findings = [f"{end} {name.lower()}: {first_key} ({fmt(first_value)}{share})."]
    if len(results) > 1:
        other = ranked.index[-1]
        opposite = "Highest" if params.order == "lowest" else "Lowest"
        findings.append(f"{opposite}: {other} ({fmt(clean(ranked.iloc[-1]))}).")

    notes = []
    if len(results) > len(shown):
        notes.append(f"Showing {len(shown)} of {len(results):,} groups.")
    if (~used).any():
        notes.append(f"{int((~used).sum()):,} row(s) with no {params.measure} are left out.")
    if MISSING_LABEL in results.index:
        notes.append(f"Rows with no {params.group_by} are grouped as {MISSING_LABEL}.")
    if params.aggregate in ("mean", "median") and any(sizes[k] < 5 for k in shown.index):
        notes.append("Some groups have fewer than 5 rows, so their figure is unreliable.")
    return ToolResult(
        tool="group_by",
        title=f"{name} by {params.group_by}",
        level="descriptive",
        findings=findings,
        table=ResultTable(columns=columns, rows=rows),
        chart=Chart(
            type="bar",
            labels=[str(k) for k in shown.index],
            series=[Series(name=name, values=[clean(v) for v in shown])],
        ),
        notes=notes,
        rows_used=int(used.sum()),
        rows_total=len(data.frame),
    )


class TrendParams(Params):
    date: str = column_field("Date column", "date")
    period: Literal["day", "week", "month", "quarter", "year"] = Field("month", title="Per")
    aggregate: Aggregate = Field("sum", title="Calculate")
    measure: str | None = column_field("Of column", "numeric", default=None)


def trend(data: Data, params: TrendParams) -> ToolResult:
    dated = periods.split(data, params.date, params.period)
    values = measured(data, params.aggregate, params.measure).loc[dated.periods.index]
    used = values.notna()
    grouped = values[used].groupby(dated.periods[used])
    results = aggregate_groups(grouped, params.aggregate).reindex(dated.span)
    sizes = grouped.size().reindex(dated.span, fill_value=0)
    name = measure_name(params.aggregate, params.measure)
    labels = [periods.label(p, params.period) for p in dated.span]
    series = [clean(v) for v in results]
    changes = [None] + [percent_change(a, b) for a, b in zip(series, series[1:])]

    notes = []
    start, stop = 0, len(series)
    if dated.unfinished_first and stop > 1:
        start = 1
        notes.append(f"The first period ({labels[0]}) is only partly covered by the data.")
    if dated.unfinished_last and stop - start > 1:
        stop -= 1
        notes.append(f"The last period ({labels[-1]}) is not finished, so it may look low.")
    empty = int((sizes == 0).sum())
    if empty:
        notes.append(f"{empty} period(s) have no rows and are left blank.")
    dropped = len(data.frame) - int(used.sum())
    if dropped:
        notes.append(f"{dropped:,} row(s) with no date or value are left out.")

    # Headline figures use only complete periods.
    complete = [(labels[i], series[i]) for i in range(start, stop) if series[i] is not None]
    findings = []
    if len(complete) > 1:
        (first_label, first), (last_label, last) = complete[0], complete[-1]
        change = percent_change(first, last)
        by = f" ({change:+.1f}%)" if change is not None else ""
        findings.append(
            f"{name} went from {fmt(first)} in {first_label} to {fmt(last)} in {last_label}{by}."
        )
    if complete:
        high = max(complete, key=lambda item: item[1])
        low = min(complete, key=lambda item: item[1])
        findings.append(
            f"Highest: {high[0]} ({fmt(high[1])}). Lowest: {low[0]} ({fmt(low[1])})."
        )
    return ToolResult(
        tool="trend",
        title=f"{name} per {params.period}",
        level="descriptive",
        findings=findings or ["There is not enough data to describe a trend."],
        table=ResultTable(
            columns=[
                TableColumn(label="Period"),
                TableColumn(label=name, format="number"),
                TableColumn(label="Rows", format="integer"),
                TableColumn(label="Change", format="percent"),
            ],
            rows=[list(r) for r in zip(labels, series, [int(s) for s in sizes], changes)],
        ),
        chart=Chart(type="line", labels=labels, series=[Series(name=name, values=series)]),
        notes=notes,
        rows_used=int(used.sum()),
        rows_total=len(data.frame),
    )
