"""Why might it have happened? Comparisons, relationships and unusual values.

These tools show where and how things differ. None of them can show what caused it.
"""

from typing import Literal

import numpy as np
import pandas as pd
from pydantic import Field
from scipy import stats

from app.analytics import periods
from app.analytics.common import (
    GROUP_KINDS,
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

CAUSE_NOTE = "This shows where the change happened, not what caused it."
MAX_CORRELATED = 15
MAX_COMPARED_GROUPS = 10
MIN_FOR_SPREAD = 10


class CompareParams(Params):
    date: str = column_field("Date column", "date")
    period: Literal["month", "quarter", "year"] = Field("quarter", title="Compare")
    aggregate: Literal["sum", "mean", "count"] = Field("sum", title="Calculate")
    measure: str | None = column_field("Of column", "numeric", default=None)
    breakdown: str | None = column_field("Break down by", *GROUP_KINDS, default=None)
    skip_unfinished: bool = Field(True, title="Leave out an unfinished latest period")


def compare_periods(data: Data, params: CompareParams) -> ToolResult:
    dated = periods.split(data, params.date, params.period)
    span, notes = dated.span, []
    if params.skip_unfinished and dated.unfinished_last and len(span) > 2:
        notes.append(f"{periods.label(span[-1], params.period)} is not finished and is left out.")
        span = span[:-1]
    if len(span) < 2:
        raise AnalysisError(f"The data covers only one {params.period}.")
    before, after = span[-2], span[-1]
    names = [periods.label(p, params.period) for p in (before, after)]
    if dated.unfinished_first and before == dated.span[0]:
        notes.append(f"{names[0]} is only partly covered by the data.")

    values = measured(data, params.aggregate, params.measure).loc[dated.periods.index]
    used = values.notna() & dated.periods.isin([before, after])
    values, period = values[used], dated.periods[used]
    totals = aggregate_groups(values.groupby(period), params.aggregate)
    if before not in totals.index or after not in totals.index:
        raise AnalysisError(f"There is no data for both {names[0]} and {names[1]}.")
    old, new = clean(totals[before]), clean(totals[after])
    name = measure_name(params.aggregate, params.measure)
    change = percent_change(old, new)
    direction = "rose" if new > old else "fell" if new < old else "did not change"
    by = f" {abs(change):.1f}%" if change is not None and new != old else ""
    findings = [
        f"{name} {direction}{by}, from {fmt(old)} in {names[0]} to {fmt(new)} in {names[1]}."
    ]
    if params.aggregate == "sum":
        # A total is (number of rows) x (average per row), so say which of the two moved.
        counts = values.groupby(period).size()
        means = values.groupby(period).mean()
        findings.append(
            f"Rows went from {counts[before]:,} to {counts[after]:,}, and the average per row "
            f"from {fmt(clean(means[before]))} to {fmt(clean(means[after]))}."
        )

    measures = [TableColumn(label=n, format="number") for n in names]
    tail = [
        TableColumn(label="Change", format="number"),
        TableColumn(label="Change %", format="percent"),
    ]
    chart = None
    if params.breakdown:
        groups = data.labels(params.breakdown).loc[values.index]
        table = aggregate_groups(values.groupby([groups, period]), params.aggregate).unstack()
        table = table.reindex(columns=[before, after])
        if params.aggregate != "mean":
            table = table.fillna(0)  # no rows in a period really is a total of nothing
        difference = table[after] - table[before]
        order = difference.abs().sort_values(ascending=False, kind="stable").index
        shown = order[:15]
        additive = params.aggregate != "mean" and new != old
        rows = []
        for key in shown:
            a, b = clean(table.loc[key, before]), clean(table.loc[key, after])
            moved = None if a is None or b is None else b - a
            row = [str(key), a, b, moved, percent_change(a, b)]
            if additive:
                row.append(clean(100 * moved / (new - old)))
            rows.append(row)
        columns = [TableColumn(label=params.breakdown), *measures, *tail]
        if additive:
            columns.append(TableColumn(label="Share of the change", format="percent"))
            notes.append(
                "Share of the change can be over 100% or negative when groups move in "
                "opposite directions."
            )
        if len(order) > len(shown):
            notes.append(f"Showing the {len(shown)} largest changes of {len(order):,} groups.")
        first = rows[0]
        if first[3]:
            moved_word = "up" if first[3] > 0 else "down"
            findings.append(
                f"The largest move was {first[0]}: {moved_word} {fmt(abs(first[3]))}."
            )
        chart = Chart(
            type="bar",
            labels=[r[0] for r in rows],
            series=[Series(name=f"Change in {name.lower()}", values=[r[3] for r in rows])],
        )
    else:
        rows = [[name, old, new, clean(new - old), change]]
        columns = [TableColumn(label="Measure"), *measures, *tail]
        chart = Chart(type="bar", labels=names, series=[Series(name=name, values=[old, new])])

    return ToolResult(
        tool="compare_periods",
        title=f"{name}: {names[1]} against {names[0]}",
        level="diagnostic",
        findings=findings,
        table=ResultTable(columns=columns, rows=rows),
        chart=chart,
        notes=[*notes, CAUSE_NOTE],
        rows_used=int(used.sum()),
        rows_total=len(data.frame),
        direction=None if old is None or new is None else "up" if new > old else
        "down" if new < old else "flat",
    )


class CorrelationParams(Params):
    columns: list[str] = Field(
        [], title="Columns", json_schema_extra={"ui": "columns", "kinds": ["numeric"]}
    )
    method: Literal["pearson", "spearman"] = Field("pearson", title="Method")


def strength(r: float) -> str:
    size = abs(r)
    if size >= 0.7:
        return "strong"
    if size >= 0.4:
        return "moderate"
    return "weak" if size >= 0.2 else "very weak"


def correlation(data: Data, params: CorrelationParams) -> ToolResult:
    notes: list[str] = []
    chosen = list(dict.fromkeys(params.columns)) or data.of_kind("numeric")
    frame = pd.DataFrame({name: data.numbers(name) for name in chosen})
    usable = [name for name in chosen if frame[name].nunique() > 1]
    if len(usable) < len(chosen):
        notes.append("Columns with only one value are left out.")
    if len(usable) < 2:
        raise AnalysisError("Correlation needs at least two number columns that vary.")
    if len(usable) > MAX_CORRELATED:
        notes.append(f"Only the first {MAX_CORRELATED} columns are compared.")
        usable = usable[:MAX_CORRELATED]

    matrix = frame[usable].corr(method=params.method, min_periods=3)
    pairs = []
    for i, first in enumerate(usable):
        for second in usable[i + 1 :]:
            r = clean(matrix.loc[first, second])
            if r is not None:
                together = int((frame[first].notna() & frame[second].notna()).sum())
                pairs.append([first, second, round(r, 3), strength(r), together])
    if not pairs:
        raise AnalysisError("There are too few rows with both values to compare.")
    pairs.sort(key=lambda p: -abs(p[2]))
    findings = [
        f"{a} and {b}: {word} {'positive' if r > 0 else 'negative'} relationship (r = {r:+.2f})."
        for a, b, r, word, _ in pairs[:3]
    ]
    kind = "straight-line" if params.method == "pearson" else "rank order"
    notes += [
        f"r runs from -1 to +1 and measures {kind} association only.",
        "Correlation does not show that one thing causes another. A column calculated from "
        "another will correlate with it.",
    ]
    return ToolResult(
        tool="correlation",
        title=f"Correlation between number columns ({params.method.title()})",
        level="diagnostic",
        findings=findings,
        table=ResultTable(
            columns=[
                TableColumn(label="First column"),
                TableColumn(label="Second column"),
                TableColumn(label="r", format="number"),
                TableColumn(label="Strength"),
                TableColumn(label="Rows", format="integer"),
            ],
            rows=pairs,
        ),
        chart=Chart(
            type="matrix",
            labels=usable,
            series=[
                Series(name=name, values=[clean(matrix.loc[name, other]) for other in usable])
                for name in usable
            ],
        ),
        notes=notes,
        rows_used=len(data.frame),
        rows_total=len(data.frame),
    )


class AnomalyParams(Params):
    column: str = column_field("Number column", "numeric")
    method: Literal["iqr", "robust_z"] = Field(
        "iqr", title="Rule", json_schema_extra={"labels": ["1.5 x IQR", "Robust z-score"]}
    )
    within: str | None = column_field("Judge within each", *GROUP_KINDS, default=None)
    limit: int = Field(50, ge=1, le=200, title="Rows to show")


def limits(values: np.ndarray, method: str) -> tuple[float, float] | None:
    """The range of ordinary values, or None if it cannot be judged."""
    if len(values) < MIN_FOR_SPREAD:
        return None
    if method == "iqr":
        q1, q3 = np.quantile(values, [0.25, 0.75])
        low, high, spread = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1), q3 - q1
    else:
        # Median and median absolute deviation are barely moved by the outliers themselves.
        middle = np.median(values)
        spread = np.median(np.abs(values - middle))
        half = 3.5 * spread / 0.6745
        low, high = middle - half, middle + half
    if not (spread > 0 and np.isfinite(low) and np.isfinite(high)):
        return None
    return float(low), float(high)


def anomalies(data: Data, params: AnomalyParams) -> ToolResult:
    values = data.numbers(params.column).dropna()
    groups = (
        data.labels(params.within).loc[values.index]
        if params.within
        else pd.Series("all", index=values.index)
    )
    found: list[tuple[float, int, str, float, float, float]] = []
    skipped = judged = 0
    for key, group in values.groupby(groups):
        bounds = limits(group.to_numpy(), params.method)
        if not bounds:
            skipped += 1
            continue
        low, high = bounds
        judged += len(group)
        outside = group[(group < low) | (group > high)]
        for position, value in outside.items():
            distance = (value - high if value > high else low - value) / (high - low)
            found.append((float(distance), int(position), str(key), float(value), low, high))
    if not judged:
        raise AnalysisError(
            "Unusual values cannot be judged: it needs at least 10 values that vary."
        )
    found.sort(key=lambda item: (-item[0], item[1]))
    shown = found[: params.limit]

    others = [c for c in data.frame.columns if c not in (params.column, params.within)][:4]
    columns = [TableColumn(label="Data row", format="integer")]
    if params.within:
        columns.append(TableColumn(label=params.within))
    columns += [
        TableColumn(label=params.column, format="number"),
        TableColumn(label="Ordinary from", format="number"),
        TableColumn(label="to", format="number"),
        *[TableColumn(label=c) for c in others],
    ]
    rows = []
    for _, position, key, value, low, high in shown:
        record = data.frame.iloc[position]
        context = [None if pd.isna(record[c]) else str(record[c])[:60] for c in others]
        group = [key] if params.within else []
        rows.append([position + 1, *group, value, low, high, *context])

    where = f" within each {params.within}" if params.within else ""
    notes = ["Unusual does not mean wrong. Check these rows before changing anything."]
    if skipped and params.within:
        notes.append(f"{skipped} group(s) with too few or identical values were not judged.")
    if len(found) > len(shown):
        notes.append(f"Showing the {len(shown)} furthest from the ordinary range.")
    return ToolResult(
        tool="anomalies",
        title=f"Unusual values of {params.column}{where}",
        level="diagnostic",
        findings=[
            f"{len(found):,} of {judged:,} values ({100 * len(found) / judged:.1f}%) are "
            f"outside the ordinary range{where}."
        ],
        table=ResultTable(columns=columns, rows=rows),
        notes=notes,
        rows_used=judged,
        rows_total=len(data.frame),
    )


class GroupTestParams(Params):
    group_by: str = column_field("Groups", *GROUP_KINDS)
    measure: str = column_field("Compare the column", "numeric")


def p_text(p: float) -> str:
    return "p < 0.001" if p < 0.001 else f"p = {p:.3f}"


def effect_size(d: float) -> str:
    size = abs(d)
    if size >= 0.8:
        return "large"
    if size >= 0.5:
        return "medium"
    return "small" if size >= 0.2 else "negligible"


def compare_groups(data: Data, params: GroupTestParams) -> ToolResult:
    if params.group_by == params.measure:
        raise AnalysisError("Choose two different columns.")
    values = data.numbers(params.measure)
    groups = data.labels(params.group_by)
    used = values.notna() & data.frame[params.group_by].notna()
    samples = {str(k): v.to_numpy() for k, v in values[used].groupby(groups[used])}
    samples = {k: v for k, v in samples.items() if len(v) >= 2}
    if len(samples) < 2:
        raise AnalysisError("This needs at least two groups with two or more values each.")
    if len(samples) > MAX_COMPARED_GROUPS:
        raise AnalysisError(
            f"'{params.group_by}' has more than {MAX_COMPARED_GROUPS} groups. "
            "Choose a column with fewer."
        )

    rows = [
        [k, len(v), clean(v.mean()), clean(np.median(v)), clean(v.std(ddof=1))]
        for k, v in samples.items()
    ]
    notes = [
        "The tests assume each row is an independent observation.",
        "A difference between groups does not show that the grouping caused it.",
    ]
    findings = []
    effect = None
    if all(np.ptp(v) == 0 for v in samples.values()):
        raise AnalysisError("Each group has identical values, so there is nothing to test.")
    with np.errstate(all="ignore"):
        if len(samples) == 2:
            (name_a, a), (name_b, b) = samples.items()
            tests = [
                ("Welch's t-test", stats.ttest_ind(a, b, equal_var=False).pvalue),
                ("Mann-Whitney U test", stats.mannwhitneyu(a, b).pvalue),
            ]
            pooled = np.sqrt(
                ((len(a) - 1) * a.var(ddof=1) + (len(b) - 1) * b.var(ddof=1))
                / (len(a) + len(b) - 2)
            )
            difference = a.mean() - b.mean()
            findings.append(
                f"Average {params.measure}: {name_a} {fmt(clean(a.mean()))}, {name_b} "
                f"{fmt(clean(b.mean()))} (difference {fmt(clean(difference))})."
            )
            d = effect = clean(difference / pooled)
            if d is not None:
                findings.append(
                    f"The size of the difference is {effect_size(d)} (Cohen's d = {d:+.2f})."
                )
        else:
            tests = [
                ("One-way ANOVA", stats.f_oneway(*samples.values()).pvalue),
                ("Kruskal-Wallis test", stats.kruskal(*samples.values()).pvalue),
            ]
            best = max(rows, key=lambda r: r[2])
            worst = min(rows, key=lambda r: r[2])
            findings.append(
                f"Average {params.measure} is highest for {best[0]} ({fmt(best[2])}) and "
                f"lowest for {worst[0]} ({fmt(worst[2])})."
            )
    results = [(name, clean(p)) for name, p in tests]
    for name, p in results:
        if p is not None:
            findings.append(f"{name}: {p_text(p)}.")
    known = [p for _, p in results if p is not None]
    if known and all(p < 0.05 for p in known):
        findings.append("A difference this large would be unlikely if the groups were alike.")
    elif known and all(p >= 0.05 for p in known):
        findings.append(
            "The data does not show a clear difference. That does not prove the groups are equal."
        )
    elif known:
        findings.append("The two tests disagree, so treat any difference as uncertain.")
    elif known:
        findings.append("The two tests disagree, so treat the difference as uncertain.")
    notes.append("With very many rows, even a tiny, unimportant difference can have a small p.")

    return ToolResult(
        tool="compare_groups",
        title=f"{params.measure} across {params.group_by}",
        level="diagnostic",
        findings=findings,
        table=ResultTable(
            columns=[
                TableColumn(label=params.group_by),
                TableColumn(label="Rows", format="integer"),
                TableColumn(label="Mean", format="number"),
                TableColumn(label="Median", format="number"),
                TableColumn(label="Std. deviation", format="number"),
            ],
            rows=rows,
        ),
        chart=Chart(
            type="bar",
            labels=[r[0] for r in rows],
            series=[Series(name=f"Average {params.measure}", values=[r[2] for r in rows])],
        ),
        notes=notes,
        effect=effect,
        rows_used=sum(len(v) for v in samples.values()),
        rows_total=len(data.frame),
    )
