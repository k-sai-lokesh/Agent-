"""Read CSV and Excel files into plain rows of text.

Every cell becomes a string (or "" when empty), so both formats then go through the same
header and type detection.
"""

import csv
import io
import zipfile
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import date, datetime
from itertools import islice
from pathlib import Path
from typing import BinaryIO

import openpyxl
import xlrd

from app.data_processing.errors import ParseError

DELIMITERS = (",", ";", "\t", "|")
NO_DELIMITER = "\x1f"  # a character that real files do not contain: one column per line
SNIFF_ROWS = 200
MAX_XLSX_UNPACKED_BYTES = 200 * 1024 * 1024


@dataclass(frozen=True)
class Limits:
    max_rows: int = 200_000
    max_columns: int = 500
    max_cells: int = 3_000_000
    max_sheets: int = 20


@dataclass
class RawSheet:
    name: str
    rows: list[list[str]]
    delimiter: str | None = None
    encoding: str | None = None
    warnings: list[str] = field(default_factory=list)


def _collect(rows: Iterable[list[str]], limits: Limits) -> list[list[str]]:
    """Keep non-empty rows, stopping as soon as a limit is passed."""
    kept: list[list[str]] = []
    cells = 0
    for row in rows:
        if not any(cell.strip() for cell in row):
            continue
        if len(row) > limits.max_columns:
            raise ParseError(f"Too many columns (the limit is {limits.max_columns:,}).")
        cells += len(row)
        kept.append(row)
        # +1 because the header row is not a data row.
        if len(kept) > limits.max_rows + 1:
            raise ParseError(f"Too many rows (the limit is {limits.max_rows:,}).")
        if cells > limits.max_cells:
            raise ParseError(f"Too much data (the limit is {limits.max_cells:,} cells).")
    return kept


# --- CSV ---------------------------------------------------------------------------


def decode(data: bytes) -> tuple[str, str, list[str]]:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16"), "utf-16", []
        except UnicodeDecodeError as error:
            raise ParseError("The file is damaged: it is not valid UTF-16 text.") from error
    if b"\x00" in data:
        raise ParseError("This is not a text file, so it cannot be read as CSV.")
    try:
        encoding = "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8"
        return data.decode(encoding), encoding, []
    except UnicodeDecodeError:
        pass
    try:
        return (
            data.decode("cp1252"),
            "cp1252",
            ["The file is not UTF-8, so it was read as Windows-1252. Check accented letters."],
        )
    except UnicodeDecodeError as error:
        raise ParseError("Unknown text encoding. Save the file as UTF-8 and try again.") from error


def _records(text: str, delimiter: str) -> Iterator[list[str]]:
    # strict=True makes broken quoting an error instead of silently merging rows.
    return csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)


def detect_delimiter(text: str) -> str:
    """Pick the delimiter that splits the first rows into the most consistent table."""
    best: tuple[tuple[bool, bool, float, int], str] | None = None
    most_split = 0.0
    errors = 0
    for delimiter in DELIMITERS:
        try:
            sample = list(islice((r for r in _records(text, delimiter) if r), SNIFF_ROWS))
        except csv.Error:
            errors += 1
            continue
        if not sample:
            continue
        widths = [len(row) for row in sample]
        most_split = max(most_split, sum(w > 1 for w in widths) / len(widths))
        counts = Counter(widths)
        width = max(counts, key=lambda w: (counts[w], w))
        if width < 2:
            continue
        consistency = counts[width] / len(widths)
        if consistency < 0.5:
            continue
        score = (consistency >= 0.9, widths[0] == width, consistency, width)
        if best is None or score > best[0]:
            best = (score, delimiter)
    if best:
        return best[1]
    if errors == len(DELIMITERS):
        raise ParseError("The file has broken quoting (a quote mark that is never closed?).")
    if most_split > 0.2:
        raise ParseError(
            "Could not tell which delimiter separates the columns. "
            "Use a comma, semicolon, tab or | on every row."
        )
    return NO_DELIMITER


def read_csv(path: Path, limits: Limits) -> list[RawSheet]:
    text, encoding, warnings = decode(path.read_bytes())
    delimiter = detect_delimiter(text)
    try:
        rows = _collect(_records(text, delimiter), limits)
    except csv.Error as error:
        raise ParseError(f"The file could not be read as CSV: {error}.") from error
    if delimiter == NO_DELIMITER:
        warnings.append("Only one column was found. Check that the file uses a normal delimiter.")
    return [
        RawSheet(
            name="data",
            rows=rows,
            delimiter=None if delimiter == NO_DELIMITER else delimiter,
            encoding=encoding,
            warnings=warnings,
        )
    ]


# --- Excel -------------------------------------------------------------------------


def _cell_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, datetime):
        midnight = value.time() == datetime.min.time()
        return value.date().isoformat() if midnight else value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return str(value)


def _trimmed(values: Iterable[object]) -> list[str]:
    row = [_cell_text(value) for value in values]
    while row and not row[-1].strip():
        row.pop()
    return row


def _check_unpacked_size(path: Path) -> None:
    """An .xlsx file is a zip; refuse one that would expand to an unreasonable size."""
    try:
        with zipfile.ZipFile(path) as archive:
            total = sum(item.file_size for item in archive.infolist())
    except zipfile.BadZipFile as error:
        raise ParseError("This is not a valid .xlsx file.") from error
    if total > MAX_XLSX_UNPACKED_BYTES:
        raise ParseError("The workbook is too large once unpacked.")


def read_xlsx(path: Path, limits: Limits) -> list[RawSheet]:
    _check_unpacked_size(path)
    # We open the file ourselves so it is always closed again, even for a damaged
    # workbook. Windows cannot delete a file that is still open.
    with path.open("rb") as handle:
        return _read_workbook(handle, limits)


def _read_workbook(handle: BinaryIO, limits: Limits) -> list[RawSheet]:
    try:
        book = openpyxl.load_workbook(handle, read_only=True, data_only=True)
    except Exception as error:  # openpyxl raises many unrelated types for damaged files
        raise ParseError("The Excel file is damaged or password protected.") from error
    try:
        if len(book.worksheets) > limits.max_sheets:
            raise ParseError(f"Too many worksheets (the limit is {limits.max_sheets}).")
        sheets = []
        for worksheet in book.worksheets:
            worksheet.reset_dimensions()  # some programs store a wrong size
            rows = _collect(map(_trimmed, worksheet.iter_rows(values_only=True)), limits)
            sheets.append(RawSheet(name=worksheet.title, rows=rows))
        return sheets
    except ParseError:
        raise
    except Exception as error:
        raise ParseError("The Excel file is damaged and could not be read.") from error
    finally:
        book.close()


def read_xls(path: Path, limits: Limits) -> list[RawSheet]:
    try:
        # Passing the bytes means xlrd never holds the file open.
        book = xlrd.open_workbook(file_contents=path.read_bytes())
    except Exception as error:
        raise ParseError("The .xls file is damaged or password protected.") from error
    if book.nsheets > limits.max_sheets:
        raise ParseError(f"Too many worksheets (the limit is {limits.max_sheets}).")

    def value(cell: xlrd.sheet.Cell) -> object:
        if cell.ctype == xlrd.XL_CELL_DATE:
            try:
                return xlrd.xldate_as_datetime(cell.value, book.datemode)
            except (ValueError, OverflowError):
                return cell.value
        if cell.ctype == xlrd.XL_CELL_BOOLEAN:
            return bool(cell.value)
        if cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK, xlrd.XL_CELL_ERROR):
            return None
        return cell.value

    return [
        RawSheet(
            name=sheet.name,
            rows=_collect(
                (_trimmed(map(value, sheet.row(i))) for i in range(sheet.nrows)), limits
            ),
        )
        for sheet in book.sheets()
    ]
