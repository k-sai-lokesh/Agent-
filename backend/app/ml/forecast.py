"""Forecast one measure over time.

Every method is scored the same way: pretend to stand at an earlier date, forecast, and
compare with what really happened. Time only ever runs forwards in that test.
"""

import warnings
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.analytics import periods
from app.analytics.common import AnalysisError, Data, fmt, measure_name, measured
from app.ml import libs

MIN_PERIODS = 8
MAX_HORIZON = 24
MAX_ORIGINS = 12
SEASON = {"day": 7, "week": 52, "month": 12, "quarter": 4}
BASELINE = "Repeat the last value"
# (values so far, steps ahead) -> forecast
Method = Callable[[np.ndarray, int], np.ndarray]


def _last(history: np.ndarray, steps: int) -> np.ndarray:
    return np.full(steps, history[-1])


def _recent_average(history: np.ndarray, steps: int) -> np.ndarray:
    return np.full(steps, history[-3:].mean())


def _trend(history: np.ndarray, steps: int) -> np.ndarray:
    at = np.arange(len(history))
    slope, start = np.polyfit(at, history, 1)
    return start + slope * np.arange(len(history), len(history) + steps)


def _same_season(season: int) -> Method:
    def method(history: np.ndarray, steps: int) -> np.ndarray:
        return np.array([history[len(history) - season + (i % season)] for i in range(steps)])

    return method


def _trend_and_season(season: int) -> Method:
    """A straight line plus one smooth wave per season, fitted together."""

    def design(at: np.ndarray) -> np.ndarray:
        angle = 2 * np.pi * at / season
        return np.column_stack([np.ones(len(at)), at, np.sin(angle), np.cos(angle)])

    def method(history: np.ndarray, steps: int) -> np.ndarray:
        weights = np.linalg.lstsq(design(np.arange(len(history))), history, rcond=None)[0]
        return design(np.arange(len(history), len(history) + steps)) @ weights

    return method


def _smoothing(season: int | None) -> Method:
    def method(history: np.ndarray, steps: int) -> np.ndarray:
        holtwinters = libs.require("statsmodels.tsa.holtwinters")
        options = {"trend": "add", "damped_trend": True, "initialization_method": "estimated"}
        if season:
            options |= {"seasonal": "add", "seasonal_periods": season}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fitted = holtwinters.ExponentialSmoothing(history, **options).fit()
        return np.asarray(fitted.forecast(steps), dtype="float64")

    return method


def _methods(unit: str, shortest: int) -> tuple[dict[str, Method], list[str]]:
    """The methods that can work with as little history as `shortest` periods."""
    season = SEASON.get(unit)
    methods: dict[str, Method] = {BASELINE: _last, "Average of the last 3": _recent_average,
                                  "Straight-line trend": _trend}
    notes = []
    if season and shortest >= season:
        methods["Same time last season"] = _same_season(season)
    if season and shortest >= max(season, 10):
        methods["Trend plus season"] = _trend_and_season(season)
    if libs.optional("statsmodels.tsa.holtwinters"):
        methods["Exponential smoothing"] = _smoothing(None)
        if season and shortest >= 2 * season:
            methods["Holt-Winters"] = _smoothing(season)
    else:
        notes.append("statsmodels could not be loaded, so exponential smoothing was not compared.")
    return methods, notes


@dataclass
class MethodScore:
    name: str
    mae: float
    rmse: float
    mape: float | None


@dataclass
class Forecast:
    measure: str
    unit: str
    history_labels: list[str]
    history: list[float]
    labels: list[str]
    values: list[float]
    low: list[float]
    high: list[float]
    scores: list[MethodScore]
    chosen: MethodScore
    baseline: MethodScore
    tested_points: int
    rows_used: int
    notes: list[str]

    @property
    def beats_baseline(self) -> bool:
        return self.chosen.mae < self.baseline.mae * 0.98


def series(data: Data, date: str, measure: str | None, aggregate: str, unit: str):
    """The measure per period, with unfinished first and last periods removed."""
    dated = periods.split(data, date, unit)
    values = measured(data, aggregate, measure).loc[dated.periods.index]
    used = values.notna()
    values, period = values[used], dated.periods[used]
    grouped = values.groupby(period)
    totals = grouped.mean() if aggregate == "mean" else grouped.sum()
    span, notes = list(dated.span), []
    if dated.unfinished_last and len(span) > 2:
        notes.append(f"{periods.label(span[-1], unit)} is not finished and is left out.")
        span = span[:-1]
    if dated.unfinished_first and len(span) > 2:
        notes.append(f"{periods.label(span[0], unit)} is only partly covered and is left out.")
        span = span[1:]
    full = totals.reindex(span)
    empty = int(full.isna().sum())
    if empty:
        if aggregate == "mean":
            full = full.interpolate(limit_direction="both")
            notes.append(f"{empty} period(s) had no rows; their value was estimated from neighbours.")
        else:
            full = full.fillna(0.0)
            notes.append(f"{empty} period(s) had no rows and count as zero.")
    return span, full.to_numpy(dtype="float64"), int(period.isin(span).sum()), notes


def run(
    data: Data, date: str, measure: str | None, aggregate: str, unit: str, horizon: int
) -> Forecast:
    span, values, rows, notes = series(data, date, measure, aggregate, unit)
    count = len(values)
    if count < MIN_PERIODS:
        raise AnalysisError(
            f"There are {count} complete {unit}s of data; at least {MIN_PERIODS} are needed to "
            "forecast and to test the forecast. Try a shorter period."
        )
    longest = min(MAX_HORIZON, count // 2)
    if horizon > longest:
        notes.append(f"Only {longest} {unit}s ahead were forecast; the history is too short for more.")
        horizon = longest

    # Test forecasts made from the last few points in time.
    shortest = max(6, count // 2)
    origins = list(range(max(shortest, count - MAX_ORIGINS), count))
    ahead = min(horizon, max(1, count // 5))
    methods, more = _methods(unit, origins[0])
    notes += more

    scores, errors = [], {}
    for name, method in methods.items():
        misses, actuals = [], []
        try:
            for origin in origins:
                actual = values[origin : origin + ahead]
                guess = method(values[:origin], len(actual))
                if not np.isfinite(guess).all():
                    raise ValueError("no finite forecast")
                misses += list(guess - actual)
                actuals += list(actual)
        except (ValueError, np.linalg.LinAlgError, FloatingPointError):
            continue
        missed, real = np.array(misses), np.array(actuals)
        mape = float(np.mean(np.abs(missed / real))) * 100 if np.all(real != 0) else None
        scores.append(MethodScore(name, float(np.mean(np.abs(missed))),
                                  float(np.sqrt(np.mean(missed**2))), mape))
        errors[name] = np.abs(missed)

    baseline = next(s for s in scores if s.name == BASELINE)
    best = min(scores, key=lambda s: s.mae)
    ahead_values = methods[best.name](values, horizon)
    band = float(np.quantile(errors[best.name], 0.8))
    spread = np.array([band * max(1.0, np.sqrt(step / ahead)) for step in range(1, horizon + 1)])
    low, high = ahead_values - spread, ahead_values + spread
    if (values >= 0).all():  # a total that was never negative is not forecast below zero
        ahead_values, low, high = (np.maximum(a, 0.0) for a in (ahead_values, low, high))

    future = [span[-1] + step for step in range(1, horizon + 1)]
    notes.append(
        "The range is how far off 8 in 10 test forecasts were, widened for later periods. It "
        "is not a guarantee."
    )
    notes.append("A forecast assumes the past pattern continues. It knows nothing of new events.")
    return Forecast(
        measure=measure_name(aggregate, measure),
        unit=unit,
        history_labels=[periods.label(p, unit) for p in span],
        history=[float(v) for v in values],
        labels=[periods.label(p, unit) for p in future],
        values=[float(v) for v in ahead_values],
        low=[float(v) for v in low],
        high=[float(v) for v in high],
        scores=sorted(scores, key=lambda s: s.mae),
        chosen=best,
        baseline=baseline,
        tested_points=len(errors[best.name]),
        rows_used=rows,
        notes=notes,
    )


def describe_score(result: Forecast) -> str:
    mape = f" ({result.chosen.mape:.0f}%)" if result.chosen.mape is not None else ""
    return (
        f"In tests on past data, '{result.chosen.name}' was off by {fmt(result.chosen.mae)} per "
        f"{result.unit} on average{mape}; repeating the last value was off by "
        f"{fmt(result.baseline.mae)}."
    )
