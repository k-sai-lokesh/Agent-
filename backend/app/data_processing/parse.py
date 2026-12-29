"""Turn an uploaded file into validated, typed tables.

The same bytes and header setting always give the same result, so the stored file is the
single source of truth and is never modified.
"""

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from app.data_processing import column_types
from app.data_processing.errors import ParseError
from app.data_processing.readers import Limits, RawSheet, read_csv, read_xls, read_xlsx

READERS = {"csv": read_csv, "tsv": read_csv, "xlsx": read_xlsx, "xls": read_xls}
HEADER_MODES = ("auto", "yes", "no")
MAX_NAME = 200
_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")
_YEAR = re.compile(r"^(?:19|20)\d\d$")


@dataclass
class ParsedSheet:
    name: str
    frame: pd.DataFrame
    kinds: list[str]  # one per column, in order
    warnings: list[str]
    header_detected: bool
    delimiter: str | None
    encoding: str | None


def clean_name(text: str, limit: int = MAX_NAME) -> str:
    return _CONTROL.sub(" ", text).strip()[:limit].strip()


def _skip_title_rows(rows: list[list[str]], warnings: list[str]) -> list[list[str]]:
    """Drop single-cell lines above a wider table, such as a report title."""
    filled = [sum(bool(c.strip()) for c in row) for row in rows]
    if not filled or max(Counter(filled).most_common(1)[0][0], 0) < 3:
        return rows
    skip = 0
    while skip < min(len(rows) - 1, 10) and filled[skip] == 1:
        skip += 1
    if skip:
        warnings.append(f"Skipped {skip} title row(s) above the table.")
    return rows[skip:]


def _has_header(first: list[str]) -> bool:
    """Column names are words; a row containing numbers or dates is data."""
    values = [c.strip() for c in first if c.strip()]
    return not any(column_types.looks_like_value(v) and not _YEAR.match(v) for v in values)


def _column_names(header: list[str], width: int, warnings: list[str]) -> list[str]:
    names: list[str] = []
    used: set[str] = set()
    renamed = 0
    for position in range(width):
        name = clean_name(header[position]) if position < len(header) else ""
        if not name:
            name = f"column_{position + 1}"
        candidate, number = name, 2
        while candidate in used:
            candidate, number = f"{name}_{number}", number + 1
        renamed += candidate != name
        used.add(candidate)
        names.append(candidate)
    if renamed:
        warnings.append(f"{renamed} repeated column name(s) were given a number suffix.")
    return names


def _even_rows(
    body: list[list[str]], width: int, strict: bool, warnings: list[str]
) -> list[list[str]]:
    """Make every row `width` long. In CSV, extra values would be lost, so that is an error."""
    short = 0
    for number, row in enumerate(body, start=1):
        if len(row) > width:
            if any(cell.strip() for cell in row[width:]):
                raise ParseError(
                    f"Data row {number} has {len(row)} values but the table has {width} columns. "
                    "A value containing the delimiter probably needs quotes."
                )
            del row[width:]
        elif len(row) < width:
            short += 1
            row.extend([""] * (width - len(row)))
    if strict and short:
        warnings.append(f"{short} row(s) had too few values; the rest were marked missing.")
    return body


def build_sheet(raw: RawSheet, header: str) -> ParsedSheet:
    warnings = list(raw.warnings)
    is_csv = raw.encoding is not None
    rows = _skip_title_rows(raw.rows, warnings)
    has_header = header == "yes" or (header == "auto" and _has_header(rows[0]))
    if not has_header and header == "auto":
        warnings.append("The first row looks like data, so columns were numbered instead.")
    head, body = (rows[0], rows[1:]) if has_header else ([], rows)
    if not body:
        raise ParseError(f"'{raw.name}' has column names but no data rows.")

    # CSV rows must match the header. Excel may have data in a column with no name.
    width = len(rows[0]) if is_csv else max(len(row) for row in rows)
    body = _even_rows([list(row) for row in body], width, is_csv, warnings)
    names = _column_names(head, width, warnings)

    columns: dict[str, pd.Series] = {}
    kinds: list[str] = []
    numbered = 0
    for position, name in enumerate(names):
        text = pd.Series([row[position].strip() for row in body], dtype="object")
        column = column_types.convert(name, text, allow_decimal_comma=raw.delimiter == ";")
        # A nameless, entirely empty column is layout noise, such as a trailing comma.
        unnamed = position >= len(head) or not head[position].strip()
        if column.kind == "empty" and unnamed and has_header:
            warnings.append(f"Removed an empty column with no name (position {position + 1}).")
            continue
        numbered += unnamed and has_header
        columns[name] = column.values
        kinds.append(column.kind)
        warnings.extend(column.notes)
        if column.kind == "empty":
            warnings.append(f"Column '{name}' has no values.")

    if numbered:
        warnings.append(f"{numbered} column(s) had no name and were numbered.")

    frame = pd.DataFrame(columns)
    return ParsedSheet(
        name=clean_name(raw.name, 100) or "data",
        frame=frame,
        kinds=kinds,
        warnings=warnings,
        header_detected=has_header,
        delimiter=raw.delimiter,
        encoding=raw.encoding,
    )


def parse_file(
    path: Path, file_type: str, header: str = "auto", limits: Limits = Limits()
) -> list[ParsedSheet]:
    raw_sheets = READERS[file_type](path, limits)
    filled = [sheet for sheet in raw_sheets if sheet.rows]
    if not filled:
        raise ParseError("The file is empty.")
    if sum(len(row) for sheet in filled for row in sheet.rows) > limits.max_cells:
        raise ParseError(f"Too much data (the limit is {limits.max_cells:,} cells).")
    sheets = [build_sheet(sheet, header) for sheet in filled]
    empty = len(raw_sheets) - len(filled)
    if empty:
        sheets[0].warnings.append(f"Skipped {empty} empty worksheet(s).")
    return sheets
