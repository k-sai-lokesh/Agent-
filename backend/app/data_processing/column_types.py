"""Decide what each column holds and convert its text to real values.

Nothing is converted unless every non-missing value fits, so no value is ever lost.
"""

import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

# Always mean "no value".
MISSING = {"", "#N/A", "N/A", "n/a", "NULL", "null", "NaN", "nan"}
# Can also be real text ("NA" = North America), so only treated as missing
# when the rest of the column is clearly numbers or dates.
SOFT_MISSING = {"NA", "None", "none", "-", "?"}

_GROUPED = r"(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})*,\d{3}|\d+)"  # 1,000 and 1,00,000
_NUMBER = re.compile(rf"^[+-]?(?:{_GROUPED}(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
_DECIMAL_COMMA = re.compile(r"^[+-]?(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d+)?$")
_LEADING_ZERO = re.compile(r"^[+-]?0\d")
_CURRENCY = re.compile(r"^([+-]?)\s*[$€£₹]\s*")
_BOOLEANS = {"true": True, "false": False, "yes": True, "no": False}

_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?$")
_DATE_FORMATS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ISO8601", _ISO),
    ("%Y/%m/%d", re.compile(r"^\d{4}/\d{1,2}/\d{1,2}$")),
    ("%d/%m/%Y", re.compile(r"^\d{1,2}/\d{1,2}/\d{4}$")),
    ("%m/%d/%Y", re.compile(r"^\d{1,2}/\d{1,2}/\d{4}$")),
    ("%d-%m-%Y", re.compile(r"^\d{1,2}-\d{1,2}-\d{4}$")),
    ("%m-%d-%Y", re.compile(r"^\d{1,2}-\d{1,2}-\d{4}$")),
    ("%d.%m.%Y", re.compile(r"^\d{1,2}\.\d{1,2}\.\d{4}$")),
    ("%d %b %Y", re.compile(r"^\d{1,2} [A-Za-z]{3} \d{4}$")),
    ("%d-%b-%Y", re.compile(r"^\d{1,2}-[A-Za-z]{3}-\d{4}$")),
    ("%b %d, %Y", re.compile(r"^[A-Za-z]{3} \d{1,2}, \d{4}$")),
)


@dataclass
class Column:
    values: pd.Series
    kind: str  # numeric, date, boolean, categorical, text or empty
    notes: list[str]


def _examples(values: list[str]) -> str:
    return ", ".join(repr(v[:30]) for v in values[:3])


def _to_number(text: str, decimal_comma: bool) -> float | None:
    symbol = _CURRENCY.match(text)
    if symbol:
        text = symbol.group(1) + text[symbol.end() :]
    if text.endswith("%"):
        text = text[:-1].rstrip()
    if decimal_comma:
        if not _DECIMAL_COMMA.match(text):
            return None
        text = text.replace(".", "").replace(",", ".")
    else:
        if not _NUMBER.match(text):
            return None
        text = text.replace(",", "")
    # "00123" is an identifier; very long digit strings would lose precision.
    if _LEADING_ZERO.match(text) or sum(c.isdigit() for c in text.split("e")[0]) > 15:
        return None
    number = float(text)
    return number if np.isfinite(number) else None


def looks_like_value(text: str) -> bool:
    """True for a number or date: used to tell a header row from a data row."""
    return _to_number(text, False) is not None or any(p.match(text) for _, p in _DATE_FORMATS)


def _numeric(name: str, present: pd.Series, allow_decimal_comma: bool) -> Column | None:
    decimal_comma = allow_decimal_comma and present.str.contains(",").any()
    decimal_comma = bool(decimal_comma) and all(_DECIMAL_COMMA.match(v) for v in present)
    numbers = [_to_number(v, decimal_comma) for v in present]
    if any(n is None for n in numbers):
        return None
    notes = []
    if decimal_comma:
        notes.append(f"Column '{name}': read a comma as the decimal point.")
    if present.str.contains("%", regex=False).any():
        notes.append(f"Column '{name}': removed % signs (12% is stored as 12).")
    if present.str.contains(r"[$€£₹]").any():
        notes.append(f"Column '{name}': removed currency symbols.")
    series = pd.Series(numbers, index=present.index, dtype="float64")
    if (series == series.round()).all() and (series.abs() < 2**53).all():
        series = series.astype("Int64")
    return Column(series, "numeric", notes)


def _date(name: str, present: pd.Series) -> Column | None:
    matches: list[tuple[str, pd.Series]] = []
    for fmt, pattern in _DATE_FORMATS:
        if not all(pattern.match(v) for v in present):
            continue
        has_zone = fmt == "ISO8601" and present.str.contains(r"T.*(?:Z|[+-]\d{2}:?\d{2})$").any()
        parsed = pd.to_datetime(present, format=fmt, errors="coerce", utc=bool(has_zone))
        if parsed.notna().all():
            matches.append((fmt, parsed))
    if not matches:
        return None
    fmt, parsed = matches[0]
    notes = []
    other = {"%d/%m/%Y": "%m/%d/%Y", "%d-%m-%Y": "%m-%d-%Y"}.get(fmt)
    if any(f == other and not p.equals(parsed) for f, p in matches):
        notes.append(f"Column '{name}': dates could be day/month or month/day; read as day/month.")
    return Column(parsed, "date", notes)


def type_mismatch(present: pd.Series) -> tuple[str, pd.Series] | None:
    """For a text column that is mostly numbers or dates: which values do not fit?

    Returns the expected type and a True/False series (True = fits), or None when the
    column is not mostly one type. Both the upload warning and the quality check use this.
    """
    for label, fits_type in (
        ("numbers", lambda v: _to_number(v, False) is not None),
        ("dates", lambda v: any(p.match(v) for _, p in _DATE_FORMATS)),
    ):
        fits = present.map(fits_type).astype(bool)
        if 0.8 <= fits.mean() < 1:
            return label, fits
    return None


def convert(name: str, raw: pd.Series, allow_decimal_comma: bool) -> Column:
    """`raw` holds stripped strings. Returns typed values with NaN/NaT for missing."""
    present = raw[~raw.isin(MISSING)]
    if present.empty:
        return Column(pd.Series(None, index=raw.index, dtype="object"), "empty", [])

    lowered = present.str.lower()
    if lowered.isin(_BOOLEANS.keys()).all() and lowered.nunique() <= 2:
        values = lowered.map(_BOOLEANS).astype("boolean")
        return Column(values.reindex(raw.index), "boolean", [])

    solid = present[~present.isin(SOFT_MISSING)]
    if not solid.empty:
        column = _numeric(name, solid, allow_decimal_comma) or _date(name, solid)
        if column:
            skipped = len(present) - len(solid)
            if skipped:
                words = sorted(set(present[present.isin(SOFT_MISSING)]))
                column.notes.append(
                    f"Column '{name}': treated {skipped} value(s) like {_examples(words)} as missing."
                )
            column.values = column.values.reindex(raw.index)
            return column

    notes = []
    mismatch = type_mismatch(present)
    if mismatch:
        label, fits = mismatch
        bad = list(dict.fromkeys(present[~fits]))
        notes.append(
            f"Column '{name}' is mostly {label}, but {int((~fits).sum())} value(s) are not "
            f"({_examples(bad)}), so it is kept as text."
        )

    values = raw.where(~raw.isin(MISSING), None).astype("str")
    unique = present.nunique()
    kind = "categorical" if unique <= max(20, len(present) // 2) else "text"
    return Column(values, kind, notes)
