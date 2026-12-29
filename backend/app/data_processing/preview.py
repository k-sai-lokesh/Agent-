"""Turn table values into something JSON can carry."""

from typing import Any

import numpy as np
import pandas as pd

MAX_TEXT = 200


def json_value(value: Any) -> str | int | float | bool | None:
    if pd.isna(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.date().isoformat() if value == value.normalize() else value.isoformat(sep=" ")
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return float(value)
    text = str(value)
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + "…"


def first_rows(frame: pd.DataFrame, limit: int) -> list[list[str | int | float | bool | None]]:
    return [[json_value(v) for v in row] for row in frame.head(limit).itertuples(index=False)]
