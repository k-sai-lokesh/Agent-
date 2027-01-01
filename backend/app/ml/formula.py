"""Spot a column that is simply calculated from others, such as revenue = units x price.

Then a model is the wrong tool for a what-if: the answer is arithmetic.
"""

from collections.abc import Callable
from dataclasses import dataclass
from itertools import combinations

import numpy as np
import pandas as pd

from app.analytics.common import AnalysisError, Data
from app.ml.features import _is_identifier

MAX_COLUMNS = 10
SAMPLE = 2000
PERCENT_WORDS = ("discount", "pct", "percent")


@dataclass
class Formula:
    text: str  # "units × unit_price × (1 − discount_pct/100)"
    columns: tuple[str, ...]
    compute: Callable[[pd.DataFrame], pd.Series]


def _numbers(table: pd.DataFrame, name: str) -> pd.Series:
    return pd.Series(table[name].to_numpy(dtype="float64", na_value=np.nan), index=table.index)


def _fits(target: np.ndarray, guess: np.ndarray) -> bool:
    known = np.isfinite(target) & np.isfinite(guess)
    if known.sum() < 20:
        return False
    miss = np.abs(guess[known] - target[known]) / np.maximum(np.abs(target[known]), 1e-9)
    return bool(np.median(miss) < 0.002 and np.quantile(miss, 0.98) < 0.01)


def _candidates(data: Data, names: list[str], frame: pd.DataFrame):
    reductions: list[tuple[str, str, float]] = [("", "", 0.0)]  # none, or (1 - column/scale)
    for name in names:
        if any(word in name.lower() for word in PERCENT_WORDS):
            values = _numbers(frame, name)
            if values.min() >= 0 and values.max() <= 100:
                scale = 1.0 if values.max() <= 1 else 100.0
                reductions.append((name, "/100" if scale == 100 else "", scale))
    for a, b in combinations(names, 2):
        for cut, shown, scale in reductions:
            if cut in (a, b):
                continue
            used = (a, b, cut) if cut else (a, b)
            text = f"{a} × {b}" + (f" × (1 − {cut}{shown})" if cut else "")

            def product(table, a=a, b=b, cut=cut, scale=scale):
                value = _numbers(table, a) * _numbers(table, b)
                return value * (1 - _numbers(table, cut) / scale) if cut else value

            yield Formula(text, used, product)
        yield Formula(f"{a} + {b}", (a, b), lambda t, a=a, b=b: _numbers(t, a) + _numbers(t, b))
    for a in names:
        for b in names:
            if a != b:
                yield Formula(f"{a} − {b}", (a, b),
                              lambda t, a=a, b=b: _numbers(t, a) - _numbers(t, b))


def find(data: Data, target: str) -> Formula | None:
    if data.kinds.get(target) != "numeric":
        return None
    try:
        data.numbers(target)
    except AnalysisError:
        return None
    names = [
        c for c in data.of_kind("numeric") if c != target and not _is_identifier(data, c)
    ][:MAX_COLUMNS]
    frame = data.frame.head(SAMPLE)
    goal = _numbers(frame, target).to_numpy()
    with np.errstate(all="ignore"):
        for formula in _candidates(data, names, frame):
            if _fits(goal, formula.compute(frame).to_numpy()):
                return formula
    return None
