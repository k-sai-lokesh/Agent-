"""Shared parts of the analytics tools."""

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

MISSING_LABEL = "(missing)"
GROUP_KINDS = ("categorical", "boolean", "text", "numeric")
# Squaring anything larger overflows, which would silently turn results into nonsense.
MAX_MAGNITUDE = 1e150
AGGREGATES = {
    "sum": "Total",
    "mean": "Average",
    "median": "Median",
    "min": "Smallest",
    "max": "Largest",
    "count": "Count of rows",
}


class AnalysisError(ValueError):
    """The request cannot be answered with this data. The message is shown to the user."""


@dataclass
class Data:
    frame: pd.DataFrame
    kinds: dict[str, str]  # column name -> numeric, date, categorical, ...

    def of_kind(self, *kinds: str) -> list[str]:
        return [name for name in self.frame.columns if self.kinds[name] in kinds]

    def column(self, name: str, *kinds: str) -> pd.Series:
        if name not in self.kinds:
            raise AnalysisError(f"There is no column called '{name[:50]}'.")
        if self.kinds[name] not in kinds:
            raise AnalysisError(
                f"Column '{name}' is {self.kinds[name]}; this needs {' or '.join(kinds)}."
            )
        return self.frame[name]

    def numbers(self, name: str) -> pd.Series:
        """A numeric column as floating point, with NaN for missing."""
        values = self.column(name, "numeric")
        numbers = values.to_numpy(dtype="float64", na_value=np.nan)
        if (np.abs(numbers) > MAX_MAGNITUDE).any():
            raise AnalysisError(f"Column '{name}' has numbers too large to calculate with.")
        return pd.Series(numbers, index=values.index)

    def labels(self, name: str) -> pd.Series:
        """A column as group names. Missing values form their own visible group."""
        values = self.column(name, *GROUP_KINDS)
        text = values.astype("str")
        if self.kinds[name] == "boolean":
            text = text.replace({"True": "Yes", "False": "No"})
        return text.where(values.notna(), MISSING_LABEL)


class Params(BaseModel):
    # Unknown parameters are refused rather than ignored.
    model_config = ConfigDict(extra="forbid")


def column_field(title: str, *kinds: str, default: Any = ...) -> Any:
    return Field(default, title=title, json_schema_extra={"ui": "column", "kinds": list(kinds)})


def clean(value: Any) -> float | None:
    """A JSON-safe number: NaN, infinity and missing become None."""
    if value is None or pd.isna(value):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def fmt(value: float | None) -> str:
    if value is None:
        return "n/a"
    if value == int(value) and abs(value) < 1e15:
        return f"{int(value):,}"
    if abs(value) >= 1000:
        return f"{value:,.0f}"
    if abs(value) >= 1:
        return f"{value:,.2f}"
    return f"{value:.4g}"


def percent_change(before: float | None, after: float | None) -> float | None:
    """Change relative to the size of the earlier value; undefined when that is zero."""
    if before is None or after is None or before == 0:
        return None
    return clean(100 * (after - before) / abs(before))


def measure_name(aggregate: str, measure: str | None) -> str:
    if aggregate == "count":
        return "Count of rows"
    return f"{AGGREGATES[aggregate]} {measure}"


def measured(data: Data, aggregate: str, measure: str | None) -> pd.Series:
    """The values to aggregate. Counting rows needs no measure column."""
    if aggregate == "count":
        return pd.Series(1.0, index=data.frame.index)
    if not measure:
        raise AnalysisError("Choose the number column to measure.")
    return data.numbers(measure)


def aggregate_groups(grouped: Any, aggregate: str) -> pd.Series:
    if aggregate == "count":
        return grouped.sum()
    if aggregate == "sum":
        # A group with no values has no total; do not report it as zero.
        return grouped.sum(min_count=1)
    return getattr(grouped, aggregate)()
