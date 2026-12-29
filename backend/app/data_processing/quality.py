"""Measure data quality. Everything here is counted from the table; nothing is assumed.

The score
---------
Four measures, each the share of data that passes one check:

    completeness  cells that are filled
    uniqueness    rows that are not a repeat of an earlier row
    validity      filled cells that fit their column's type
    consistency   filled cells spelled the same way as the rest ("North", not "north")

    score = 100 x completeness x uniqueness x validity x consistency

Multiplying needs no invented weights: every problem lowers the score. Outliers are
reported but not scored, because an unusual value is often a true one.
"""

import math
from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

from app.data_processing import column_types
from app.data_processing.preview import json_value
from app.schemas.quality import (
    ColumnQuality,
    Dimension,
    Issue,
    NumericStats,
    Outliers,
    QualityReport,
    Severity,
    SheetQuality,
    TopValue,
)

ENGINE_VERSION = 1
MIN_VALUES_FOR_OUTLIERS = 10
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}
TEXT_KINDS = ("categorical", "text")


@dataclass
class Table:
    name: str
    frame: pd.DataFrame
    kinds: list[str]


def percent(fraction: float) -> float:
    """One decimal, rounded down, so 100 appears only when nothing at all is wrong."""
    return math.floor(fraction * 1000 + 1e-9) / 10


def _share(part: int, whole: int) -> float:
    return part / whole if whole else 0.0


def _share_text(part: int, whole: int) -> str:
    share = 100 * _share(part, whole)
    return "under 0.1%" if 0 < share < 0.1 else f"{share:.1f}%"


def _level(part: int, whole: int, medium: float, high: float | None = None) -> Severity:
    share = _share(part, whole)
    if high is not None and share > high:
        return "high"
    return "medium" if share > medium else "low"


def _finite(value: object) -> float | None:
    if value is None or pd.isna(value):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _inconsistent(present: pd.Series) -> tuple[int, list[str]]:
    """Values that differ from the usual spelling only in capitals or spacing."""
    keys = present.str.split().str.join(" ").str.casefold()
    spellings = pd.DataFrame({"key": keys, "value": present}).value_counts()
    count, examples = 0, []
    for _, group in spellings.groupby(level="key"):
        if len(group) > 1:
            count += int(group.sum() - group.max())
            values = group.sort_values(ascending=False).index.get_level_values("value")
            examples.append(" / ".join(repr(v[:30]) for v in values[:3]))
    return count, examples[:3]


def _outliers(numbers: np.ndarray) -> Outliers | None:
    """The usual 1.5 x IQR rule. IQR is the width of the middle half of the values."""
    if len(numbers) < MIN_VALUES_FOR_OUTLIERS:
        return None
    q1, q3 = np.quantile(numbers, [0.25, 0.75])
    spread = q3 - q1
    low, high = q1 - 1.5 * spread, q3 + 1.5 * spread
    # With no spread, every different value would be "unusual", which says nothing.
    if not (spread > 0 and math.isfinite(low) and math.isfinite(high)):
        return None
    count = int(((numbers < low) | (numbers > high)).sum())
    return Outliers(count=count, low=float(low), high=float(high))


def _column(
    name: str, series: pd.Series, kind: str, rows: int, issues: list[Issue]
) -> ColumnQuality:
    present = series.dropna()
    missing = rows - len(present)
    unique = int(present.nunique())
    result = ColumnQuality(
        name=name,
        kind=kind,
        score=0,
        missing_count=missing,
        unique_count=unique,
        invalid_count=0,
        inconsistent_count=0,
    )

    def issue(severity: Severity, message: str) -> None:
        issues.append(Issue(severity=severity, column=name, message=message))

    if present.empty:
        issue("high", "This column has no values at all.")
        return result
    if missing:
        issue(
            _level(missing, rows, 0.05, 0.2),
            f"{missing:,} value(s) are missing ({_share_text(missing, rows)}).",
        )
    if unique == 1 and rows > 1:
        issue("info", "Every filled row has the same value.")

    if kind in TEXT_KINDS:
        text = present.astype("str")
        mismatch = column_types.type_mismatch(text)
        if mismatch:
            expected, fits = mismatch
            result.invalid_count = int((~fits).sum())
            bad = ", ".join(repr(v[:30]) for v in list(dict.fromkeys(text[~fits]))[:3])
            issue(
                _level(result.invalid_count, len(present), 0, 0.05),
                f"{result.invalid_count:,} value(s) are not {expected} like the rest ({bad}).",
            )
        if unique == rows and rows >= 20:
            issue("info", "Every value is different, so this looks like an identifier.")
    if kind == "categorical":
        result.inconsistent_count, examples = _inconsistent(present.astype("str"))
        if result.inconsistent_count:
            issue(
                _level(result.inconsistent_count, len(present), 0.05),
                f"{result.inconsistent_count:,} value(s) are spelled differently from the usual "
                f"form ({'; '.join(examples)}).",
            )

    if kind in ("categorical", "boolean", "text"):
        top = present.astype("str").str.lower() if kind == "boolean" else present.astype("str")
        result.top_values = [
            TopValue(value=str(value)[:100], count=int(count))
            for value, count in top.value_counts().head(5).items()
        ]
    elif kind == "numeric":
        numbers = present.to_numpy(dtype="float64")
        with np.errstate(over="ignore", invalid="ignore"):
            result.stats = NumericStats(
                min=_finite(numbers.min()),
                max=_finite(numbers.max()),
                mean=_finite(numbers.mean()),
                median=_finite(np.median(numbers)),
                std=_finite(numbers.std(ddof=1)) if len(numbers) > 1 else None,
            )
            result.outliers = _outliers(numbers)
        if result.outliers and result.outliers.count:
            low, high = result.outliers.low, result.outliers.high
            if not (numbers < low).any():
                where = f"above {high:,.6g}"
            elif not (numbers > high).any():
                where = f"below {low:,.6g}"
            else:
                where = f"outside {low:,.6g} to {high:,.6g}"
            issue(
                "info",
                f"{result.outliers.count:,} unusual value(s) {where}. "
                "Check them; they are not necessarily wrong.",
            )
        negative = int((numbers < 0).sum())
        if 0 < negative <= 0.05 * len(numbers):
            issue("info", f"{negative:,} negative value(s) in a column that is otherwise not.")
    elif kind == "date":
        first, last = present.min(), present.max()
        result.first_date, result.last_date = str(json_value(first)), str(json_value(last))
        latest = date.today().year + 10
        odd = int(((present.dt.year < 1900) | (present.dt.year > latest)).sum())
        if odd:
            issue("info", f"{odd:,} date(s) before 1900 or after {latest}. Check them.")

    filled = len(present)
    result.score = percent(
        _share(filled, rows)
        * (1 - _share(result.invalid_count, filled))
        * (1 - _share(result.inconsistent_count, filled))
    )
    return result


def _sheet(position: int, table: Table) -> tuple[SheetQuality, float]:
    """The sheet's report and its exact (unrounded) score between 0 and 1."""
    frame = table.frame
    rows, width = frame.shape
    issues: list[Issue] = []
    columns = [
        _column(name, frame[name], kind, rows, issues)
        for name, kind in zip(frame.columns, table.kinds)
    ]

    cells = rows * width
    missing = sum(c.missing_count for c in columns)
    filled = cells - missing
    duplicates = int(frame.duplicated().sum())
    invalid = sum(c.invalid_count for c in columns)
    inconsistent = sum(c.inconsistent_count for c in columns)
    if duplicates:
        issues.append(
            Issue(
                severity=_level(duplicates, rows, 0.05),
                column=None,
                message=f"{duplicates:,} row(s) repeat an earlier row "
                f"({_share_text(duplicates, rows)}).",
            )
        )

    exact = 1.0
    dimensions = []
    for key, label, problems, checked in (
        ("completeness", "Completeness", missing, cells),
        ("uniqueness", "Uniqueness", duplicates, rows),
        ("validity", "Validity", invalid, filled),
        ("consistency", "Consistency", inconsistent, filled),
    ):
        fraction = 1 - _share(problems, checked)
        exact *= fraction
        dimensions.append(
            Dimension(
                key=key, label=label, score=percent(fraction), problems=problems, checked=checked
            )
        )

    issues.sort(key=lambda i: SEVERITY_ORDER[i.severity])  # stable: column order is kept
    report = SheetQuality(
        position=position,
        name=table.name,
        score=percent(exact),
        row_count=rows,
        column_count=width,
        dimensions=dimensions,
        issues=issues,
        columns=columns,
    )
    return report, exact


def profile(tables: list[Table]) -> QualityReport:
    """A report for a whole file. Worksheets count in proportion to their number of cells."""
    results = [_sheet(position, table) for position, table in enumerate(tables)]
    weights = [sheet.row_count * sheet.column_count for sheet, _ in results]
    total = sum(weights)
    score = sum(exact * w for (_, exact), w in zip(results, weights)) / total if total else 0.0
    return QualityReport(
        score=percent(score), engine_version=ENGINE_VERSION, sheets=[s for s, _ in results]
    )
