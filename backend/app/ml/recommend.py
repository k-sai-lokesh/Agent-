"""Recommendations, each tied to numbers computed from the data.

Fixed rules, no language model. Every recommendation says what was seen, what it could be
worth if the assumption holds, and how much to trust it.
"""

from dataclasses import dataclass

import pandas as pd
from scipy import stats

from app.analytics import periods
from app.analytics.common import AnalysisError, Data, fmt
from app.ml import features, supervised

MAX_GROUPS = 20
MAX_RECOMMENDATIONS = 5
MIN_SEGMENT = 30
UNWANTED = ("churn", "churned", "default", "fraud", "cancel", "cancelled", "return", "returned",
            "complaint", "failed", "failure", "late", "lost")
# For these numbers less is better, so the rules for growing a number would advise backwards.
LESS_IS_BETTER = ("cost", "expense", "spend", "ticket", "complaint", "return", "refund", "defect",
                  "loss", "delay", "churn", "debt", "days")


@dataclass
class Recommendation:
    action: str
    evidence: str
    value: str
    confidence: str  # High, Medium or Low


def _group_columns(data: Data, target: str) -> list[str]:
    return [
        c for c in data.of_kind("categorical", "boolean")
        if c != target and 2 <= data.frame[c].nunique() <= MAX_GROUPS
    ]


def _segments(data: Data, target: str):
    """(column, description, mask) for every group worth looking at."""
    for column in _group_columns(data, target):
        labels = data.labels(column)
        for value in sorted(labels.unique()):
            yield column, f"{column} is {value}", labels == value
    for column in data.of_kind("numeric"):
        if column == target or features._is_identifier(data, column):
            continue
        numbers = data.numbers(column)
        if numbers.nunique() < 5:
            continue
        parts = pd.qcut(numbers, 4, duplicates="drop")
        for part in parts.cat.categories:
            inside = numbers[parts == part]
            yield (column, f"{column} is from {fmt(inside.min())} to {fmt(inside.max())}",
                   parts == part)


def for_outcome(data: Data, target: str) -> tuple[list[Recommendation], list[str], int]:
    known = data.frame[target].notna()
    labels = data.labels(target)
    counts = labels[known].value_counts()
    names = sorted(counts.index, key=lambda v: (counts[v], v != "Yes"))
    positive = str(names[0])
    hit = (labels == positive) & known
    overall = hit.sum() / known.sum()
    unwanted = any(w in features._words(target) for w in UNWANTED) and positive not in ("No", "0")

    best: dict[str, tuple[float, Recommendation]] = {}
    for column, where, mask in _segments(data, target):
        if features._leak(data, column, target, data.frame[column][known], labels[known],
                          "classification"):
            continue
        mask = mask & known
        size, found = int(mask.sum()), int(hit[mask].sum())
        if size < max(MIN_SEGMENT, 0.05 * known.sum()):
            continue
        rate = found / size
        if rate < overall * 1.2:
            continue
        chance = stats.binomtest(found, size, overall, alternative="greater").pvalue
        if chance >= 0.01:
            continue
        excess = found - size * overall
        if column in best and best[column][0] >= excess:
            continue
        action = (f"Work first on rows where {where}" if unwanted
                  else f"Look into why rows where {where} differ")
        value = (f"At the overall rate there would be about {excess:,.0f} fewer."
                 if unwanted else f"About {excess:,.0f} more than the overall rate would give.")
        best[column] = (excess, Recommendation(
            action,
            f"{rate:.0%} of these {size:,} rows have {target} = {positive}, "
            f"against {overall:.0%} overall.",
            value,
            "High" if size >= 100 and chance < 0.001 else "Medium",
        ))
    ranked = [r for _, r in sorted(best.values(), key=lambda item: -item[0])]

    notes = []
    try:
        trained = supervised.train(data, target)
    except AnalysisError:
        pass
    else:
        if trained.beats_baseline and trained.importance:
            top = ", ".join(f"{n} ({s:.0%})" for n, s in trained.importance[:3])
            notes.append(f"The best model relies most on: {top}.")
    return ranked[:MAX_RECOMMENDATIONS], notes, int(known.sum())


def for_measure(data: Data, target: str) -> tuple[list[Recommendation], list[str], int]:
    values = data.numbers(target)
    known = values.notna()
    total, overall = values[known].sum(), values[known].mean()
    found: list[Recommendation] = []
    notes: list[str] = []
    columns = _group_columns(data, target)

    # 1. The group that fell most between the last two complete quarters.
    dates = data.of_kind("date")
    if dates and columns:
        try:
            dated = periods.split(data, dates[0], "quarter")
        except AnalysisError:
            dated = None
        if dated:
            span = dated.span[:-1] if dated.unfinished_last else dated.span
            if len(span) >= 2:
                before, after = span[-2], span[-1]
                worst: tuple[float, str, float, float] | None = None
                for column in columns:
                    groups = data.labels(column).loc[dated.periods.index]
                    sums = values.loc[dated.periods.index].groupby([groups, dated.periods]).sum()
                    for group in groups.unique():
                        old = float(sums.get((group, before), 0.0))
                        new = float(sums.get((group, after), 0.0))
                        fell = old > 0 and new < old * 0.95
                        if fell and (worst is None or new - old < worst[0]):
                            worst = (new - old, f"{column} is {group}", old, new)
                if worst:
                    change, where, old, new = worst
                    names = [periods.label(p, "quarter") for p in (before, after)]
                    found.append(Recommendation(
                        f"Find out why {target} fell where {where}",
                        f"It went from {fmt(old)} in {names[0]} to {fmt(new)} in {names[1]}.",
                        f"Winning it back is worth {fmt(-change)} a quarter.",
                        "Medium",
                    ))

    # 2. Discounts that do not pay for themselves.
    for column in data.of_kind("numeric"):
        if column == target or "discount" not in column.lower():
            continue
        discount = data.numbers(column)
        with_it = values[known & (discount > 0)]
        without = values[known & (discount == 0)]
        if min(len(with_it), len(without)) < MIN_SEGMENT:
            continue
        test = stats.ttest_ind(with_it, without, equal_var=False).pvalue
        if with_it.mean() <= without.mean() * 1.02:
            found.append(Recommendation(
                f"Review the use of '{column}'",
                f"Rows with a discount average {fmt(with_it.mean())} of {target}; rows without "
                f"average {fmt(without.mean())}.",
                f"{len(with_it):,} discounted rows are not bringing in more each.",
                "High" if len(with_it) >= 200 else "Medium",
            ))
        elif test < 0.05:
            notes.append(f"Discounted rows bring in more each. Without cost data it is unknown "
                         f"whether '{column}' is profitable.")

    # 3 and 4. Where the money comes from, and where each row is worth most.
    if columns:
        promoted = None
        column = max(
            columns,
            key=lambda c: values[known].groupby(data.labels(c)[known]).mean().std(),
        )
        groups = data.labels(column)[known]
        sums = values[known].groupby(groups).sum()
        means = values[known].groupby(groups).mean()
        sizes = groups.value_counts()
        richest = means[sizes >= MIN_SEGMENT].idxmax() if (sizes >= MIN_SEGMENT).any() else None
        if richest is not None and means[richest] > overall * 1.1:
            promoted = richest
            share = sizes[richest] / len(groups)
            gain = 0.05 * len(groups) * (means[richest] - overall)
            found.append(Recommendation(
                f"Try to win more rows where {column} is {richest}",
                f"They average {fmt(means[richest])} of {target} against {fmt(overall)} overall, "
                f"and are {share:.0%} of rows.",
                f"Example: moving 5% of all rows into this group would add about {fmt(gain)}.",
                "Medium" if sizes[richest] >= 100 else "Low",
            ))
        if total > 0:
            top = sums.idxmax()
            if sums[top] / total >= 0.3 and top != promoted:
                found.append(Recommendation(
                    f"Protect {column} = {top}",
                    f"It brings {sums[top] / total:.0%} of all {target} ({fmt(sums[top])}).",
                    f"Losing a tenth of it would cost {fmt(0.1 * sums[top])}.",
                    "High",
                ))
    return found[:MAX_RECOMMENDATIONS], notes, int(known.sum())


def recommend(data: Data, target: str) -> tuple[list[Recommendation], list[str], int]:
    task = features.target_task(data, target)
    if task == "classification":
        if data.frame[target].nunique() != 2:
            raise AnalysisError("Recommendations need a number column or a yes/no outcome.")
        found, notes, rows = for_outcome(data, target)
    else:
        if any(w.startswith(LESS_IS_BETTER) for w in features._words(target)):
            raise AnalysisError(
                f"Recommendations treat a higher number as better, so they cannot yet advise "
                f"on '{target}', where lower is usually better."
            )
        found, notes, rows = for_measure(data, target)
    notes.append("These come from patterns in past data. They are not proof that an action "
                 "will work; try each on a small scale first.")
    return found, notes, rows
