"""Calendar periods for trends and comparisons."""

from dataclasses import dataclass

import pandas as pd

from app.analytics.common import AnalysisError, Data

PERIODS = {"day": "D", "week": "W", "month": "M", "quarter": "Q", "year": "Y"}
MAX_PERIODS = 1000


@dataclass
class Dated:
    periods: pd.Series  # the period of every dated row
    span: list[pd.Period]  # every period from first to last, including empty ones
    unfinished_first: bool
    unfinished_last: bool


def label(period: pd.Period, unit: str) -> str:
    if unit == "quarter":
        return f"{period.year} Q{period.quarter}"
    if unit == "week":
        return f"week of {period.start_time.date().isoformat()}"
    return str(period)


def split(data: Data, column: str, unit: str) -> Dated:
    dates = data.column(column, "date").dropna()
    if dates.empty:
        raise AnalysisError(f"Column '{column}' has no dates.")
    if dates.dt.tz is not None:
        dates = dates.dt.tz_convert("UTC").dt.tz_localize(None)
    dates = dates.dt.normalize()
    periods = dates.dt.to_period(PERIODS[unit])
    first, last = periods.min(), periods.max()
    if (last - first).n + 1 > MAX_PERIODS:
        raise AnalysisError("That makes too many periods to show. Choose a longer period.")

    # How often the data is recorded (daily, monthly...), to tell whether the first and
    # last periods are only partly covered.
    distinct = pd.Series(dates.unique()).sort_values()
    gap = distinct.diff().median()
    if pd.isna(gap) or gap < pd.Timedelta(days=1):
        gap = pd.Timedelta(days=1)
    return Dated(
        periods=periods,
        span=list(pd.period_range(first, last, freq=PERIODS[unit])),
        unfinished_first=bool(distinct.iloc[0] - gap >= first.start_time),
        unfinished_last=bool(distinct.iloc[-1] + gap <= last.end_time),
    )
