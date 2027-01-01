"""Which column can be predicted, and which columns may be used to predict it."""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from app.analytics.common import MAX_MAGNITUDE, AnalysisError, Data

TARGET_WORDS = (
    "revenue", "sales", "profit", "price", "amount", "quantity", "demand", "income",
    "customers", "churn", "churned", "target",
)
MIN_ROWS = 50
MIN_PER_CLASS = 10
MAX_CLASSES = 10
MAX_CATEGORIES = 50
MAX_FEATURES = 30
MAX_MISSING = 0.6
COPY_CORRELATION = 0.995


def _words(name: str) -> list[str]:
    return [w for w in "".join(c if c.isalnum() else " " for c in name.lower()).split() if w]


def _is_identifier(data: Data, name: str) -> bool:
    words = _words(name)
    if words and words[-1] == "id":
        return True
    return data.kinds[name] == "text" and data.frame[name].nunique() >= len(data.frame) > 1


@dataclass
class TargetOption:
    column: str
    task: str  # "regression" or "classification"
    reason: str
    suggested: bool
    yes_no: bool = False  # an outcome with exactly two values


def target_task(data: Data, name: str) -> str:
    """What kind of prediction this column allows. Raises when none does."""
    if name not in data.kinds:
        raise AnalysisError(f"There is no column called '{name[:50]}'.")
    kind, values = data.kinds[name], data.frame[name].dropna()
    unique = values.nunique()
    if unique < 2:
        raise AnalysisError(f"Column '{name}' holds fewer than two different values.")
    if _is_identifier(data, name):
        raise AnalysisError(f"Column '{name}' identifies rows, so there is nothing to predict.")
    if kind == "boolean" or (kind == "numeric" and unique == 2):
        return "classification"
    if kind == "numeric":
        return "regression"
    if kind in ("categorical", "text") and unique <= MAX_CLASSES:
        return "classification"
    raise AnalysisError(
        f"Column '{name}' is {kind} with {unique:,} values; choose a number column or one "
        f"with at most {MAX_CLASSES} categories."
    )


def check_enough(name: str, task: str, target: pd.Series) -> None:
    if len(target) < MIN_ROWS:
        raise AnalysisError(
            f"Only {len(target)} rows have a value for '{name}'. At least {MIN_ROWS} are "
            "needed to train and test a model."
        )
    if task == "classification":
        smallest = target.value_counts().min()
        if smallest < MIN_PER_CLASS:
            raise AnalysisError(
                f"One outcome of '{name}' appears only {smallest} time(s). At least "
                f"{MIN_PER_CLASS} of each are needed."
            )


def target_options(data: Data) -> list[TargetOption]:
    """Every column that could be predicted, the likeliest first."""
    options = []
    for name in data.frame.columns:
        try:
            task = target_task(data, name)
            check_enough(name, task, data.frame[name].dropna())
        except AnalysisError:
            continue
        named = next((w for w in TARGET_WORDS if w in _words(name)), None)
        missing = data.frame[name].isna().mean()
        if missing > 0.3:
            named = None
        what = "a number" if task == "regression" else "an outcome"
        reason = f"'{name}' is {what}"
        if named:
            reason += " and its name suggests it is worth predicting"
        if missing:
            reason += f"; {missing:.0%} of its values are missing"
        yes_no = task == "classification" and data.frame[name].nunique() == 2
        options.append(TargetOption(name, task, reason + ".", bool(named), yes_no))
    rank = {w: i for i, w in enumerate(TARGET_WORDS)}
    return sorted(
        options,
        key=lambda o: (not o.suggested, min((rank.get(w, 99) for w in _words(o.column)), default=99)),
    )


@dataclass
class Features:
    table: pd.DataFrame  # one row per usable row of the data
    numeric: list[str]
    categorical: list[str]
    target: pd.Series
    order: pd.Series | None  # dates, when the split must respect time
    order_column: str | None
    excluded: list[str] = field(default_factory=list)  # "name: why"
    date_parts: dict[str, str] = field(default_factory=dict)  # derived name -> date column


def _leak(data: Data, name: str, target: str, values: pd.Series, y: pd.Series, task: str) -> str | None:
    """A column that all but contains the answer."""
    if data.kinds[target] != "numeric":
        # "churn_date" or "churn_reason" beside "churned"
        stems = {w.removesuffix("ed") for w in _words(target) if len(w) >= 4}
        if stems & {w.removesuffix("ed") for w in _words(name)}:
            return "its name suggests it is recorded together with the outcome"
    numbers = y if task == "regression" else pd.Series(pd.factorize(y)[0], index=y.index)
    if data.kinds[name] == "numeric":
        pair = pd.concat([values, numbers], axis=1).dropna()
        if len(pair) > 2 and pair.iloc[:, 0].nunique() > 1 and pair.iloc[:, 1].nunique() > 1:
            if abs(np.corrcoef(pair.iloc[:, 0], pair.iloc[:, 1])[0, 1]) >= COPY_CORRELATION:
                return "it moves exactly with the target, like a copy of it"
    elif task == "classification" and values.nunique() <= MAX_CLASSES:
        if (y.groupby(values).nunique() == 1).all() and values.nunique() >= y.nunique():
            return "each of its values always has the same outcome"
    return None


def build(data: Data, target: str, chosen: list[str] | None = None) -> tuple[str, Features]:
    """The inputs and the answer, with a written reason for every column left out."""
    task = target_task(data, target)
    keep = data.frame[target].notna()
    frame = data.frame[keep]
    if task == "regression":
        y = data.numbers(target)[keep]
    else:
        y = data.labels(target)[keep]
    check_enough(target, task, y)

    if chosen:
        unknown = [c for c in chosen if c not in data.kinds or c == target]
        if unknown:
            raise AnalysisError(f"'{unknown[0][:50]}' cannot be used as an input.")
    table: dict[str, pd.Series] = {}
    numeric: list[str] = []
    categorical: list[str] = []
    excluded: list[str] = []
    date_parts: dict[str, str] = {}
    order_column = next((c for c in data.of_kind("date") if c != target), None)

    for name in chosen or [c for c in data.frame.columns if c != target]:
        kind, values = data.kinds[name], frame[name]
        if kind == "empty":
            excluded.append(f"{name}: it is empty")
        elif _is_identifier(data, name):
            excluded.append(f"{name}: it only identifies rows")
        elif values.isna().mean() > MAX_MISSING:
            excluded.append(f"{name}: mostly missing")
        elif values.nunique() < 2:
            excluded.append(f"{name}: it never changes")
        elif kind == "date":
            dates = values.dt.tz_convert("UTC").dt.tz_localize(None) if values.dt.tz else values
            parts = {
                f"{name} (month)": dates.dt.month,
                f"{name} (weekday)": dates.dt.dayofweek,
                f"{name} (days since start)": (dates - dates.min()).dt.days,
            }
            for part, series in parts.items():
                table[part] = series.astype("float64")
                numeric.append(part)
                date_parts[part] = name
        else:
            if kind == "numeric":
                column = data.numbers(name)[keep]
            else:
                column = data.labels(name)[keep]
                if column.nunique() > MAX_CATEGORIES:
                    excluded.append(f"{name}: too many different values")
                    continue
            why = _leak(data, name, target, column, y, task)
            if why:
                excluded.append(f"{name}: {why}")
                continue
            table[name] = column
            (numeric if kind == "numeric" else categorical).append(name)

    if not table:
        raise AnalysisError("No column is left to predict from.")
    if len(table) > MAX_FEATURES:
        for name in list(table)[MAX_FEATURES:]:
            del table[name]
            excluded.append(f"{name}: only the first {MAX_FEATURES} inputs are used")
        numeric = [c for c in numeric if c in table]
        categorical = [c for c in categorical if c in table]

    result = pd.DataFrame(table, index=frame.index)
    if numeric and (result[numeric].abs() > MAX_MAGNITUDE).any().any():
        raise AnalysisError("Some numbers are too large to calculate with.")
    order = frame[order_column] if order_column else None
    if order is not None and order.notna().mean() < 0.9:
        order = order_column = None
    return task, Features(
        result, numeric, categorical, y, order, order_column, excluded, date_parts
    )
