"""File parsing. These need no database."""

from datetime import datetime
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

from app.data_processing.errors import ParseError
from app.data_processing.parse import ParsedSheet, parse_file
from app.data_processing.readers import Limits

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def parse(tmp_path: Path):
    def run(content: str | bytes, header: str = "auto", **limits: int) -> ParsedSheet:
        path = tmp_path / "file.csv"
        path.write_bytes(content.encode() if isinstance(content, str) else content)
        return parse_file(path, "csv", header, Limits(**limits))[0]

    return run


def kinds(sheet: ParsedSheet) -> dict[str, str]:
    return dict(zip(sheet.frame.columns, sheet.kinds))


@pytest.mark.parametrize("delimiter", [",", ";", "\t", "|"])
def test_finds_the_delimiter(parse, delimiter: str) -> None:
    sheet = parse(delimiter.join(["a", "b"]) + "\n" + delimiter.join(["1", "x"]) + "\n")
    assert sheet.delimiter == delimiter
    assert list(sheet.frame.columns) == ["a", "b"]


def test_reads_quotes_escapes_and_a_byte_order_mark(parse) -> None:
    sheet = parse('﻿name,note\nasha,"a, b"\nravi,"said ""hi"""\n'.encode("utf-8"))
    assert list(sheet.frame.columns) == ["name", "note"]
    assert sheet.frame["note"].tolist() == ["a, b", 'said "hi"']


def test_says_when_a_file_is_not_utf8(parse) -> None:
    sheet = parse("city,n\nZürich,1\n".encode("cp1252"))
    assert sheet.frame["city"].tolist() == ["Zürich"]
    assert any("Windows-1252" in w for w in sheet.warnings)


def test_detects_column_types(parse) -> None:
    sheet = parse(
        "qty,price,when,paid,region,code\n"
        '1,"$1,200.50",2026-01-02,yes,North,00123\n'
        "2,5,2026-01-03,no,South,00456\n"
    )
    assert kinds(sheet) == {
        "qty": "numeric",
        "price": "numeric",
        "when": "date",
        "paid": "boolean",
        "region": "categorical",
        "code": "categorical",  # leading zeros: an identifier, not a number
    }
    assert sheet.frame["price"].tolist() == [1200.5, 5.0]
    assert sheet.frame["code"].tolist() == ["00123", "00456"]


def test_reads_european_decimals_in_semicolon_files(parse) -> None:
    sheet = parse("v;d\n1,5;13/01/2026\n2,25;14/01/2026\n")
    assert sheet.frame["v"].tolist() == [1.5, 2.25]
    assert sheet.frame["d"].iloc[0] == pd.Timestamp("2026-01-13")


def test_warns_when_day_and_month_are_ambiguous(parse) -> None:
    sheet = parse("d,n\n01/02/2026,1\n03/04/2026,2\n")
    assert sheet.frame["d"].iloc[0] == pd.Timestamp("2026-02-01")
    assert any("day/month" in w for w in sheet.warnings)


def test_keeps_mostly_numeric_text_and_says_why(parse) -> None:
    sheet = parse("v\n" + "".join(f"{i}\n" for i in range(9)) + "oops\n")
    assert kinds(sheet) == {"v": "categorical"}
    assert "oops" in sheet.frame["v"].tolist()
    assert any("'oops'" in w for w in sheet.warnings)


def test_counts_missing_values_without_losing_na_as_text(parse) -> None:
    sheet = parse("n,region\n1,NA\nNA,EU\n,NA\n")
    assert sheet.frame["n"].isna().sum() == 2
    assert sheet.frame["region"].tolist() == ["NA", "EU", "NA"]  # North America


def test_numbers_columns_when_there_is_no_header(parse) -> None:
    sheet = parse("1,2\n3,4\n")
    assert not sheet.header_detected
    assert list(sheet.frame.columns) == ["column_1", "column_2"]
    assert len(sheet.frame) == 2


def test_header_choice_overrides_detection(parse) -> None:
    assert len(parse("1,2\n3,4\n", header="yes").frame) == 1
    assert len(parse("a,b\nc,d\n", header="no").frame) == 2


def test_years_are_column_names(parse) -> None:
    assert list(parse("region,2024,2025\nN,1,2\n").frame.columns) == ["region", "2024", "2025"]


def test_skips_a_title_above_the_table(parse) -> None:
    sheet = parse("Sales report\n\nr,u,v\nN,1,2\nS,3,4\n")
    assert list(sheet.frame.columns) == ["r", "u", "v"]
    assert any("title row" in w for w in sheet.warnings)


def test_renames_repeated_and_removes_empty_unnamed_columns(parse) -> None:
    sheet = parse("a,a,,\n1,2,,\n")
    assert list(sheet.frame.columns) == ["a", "a_2"]


def test_pads_short_rows_and_says_so(parse) -> None:
    sheet = parse("a,b,c\n1,2\n3,4,5\n")
    assert sheet.frame["c"].isna().sum() == 1
    assert any("too few values" in w for w in sheet.warnings)


def test_one_column_is_reported(parse) -> None:
    sheet = parse("name\nalice\nbob\n")
    assert list(sheet.frame.columns) == ["name"]
    assert any("Only one column" in w for w in sheet.warnings)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("", "empty"),
        ("a,b\n", "no data rows"),
        ("a,b\n1,2,3\n", "has 3 values"),
        ('a,b\n"x,1\n2,3\n', "quot"),
        (b"a,b\n\x00\x01", "not a text file"),
    ],
)
def test_refuses_files_it_cannot_read_reliably(parse, content, message: str) -> None:
    with pytest.raises(ParseError, match=message):
        parse(content)


def test_enforces_limits(parse) -> None:
    with pytest.raises(ParseError, match="Too many rows"):
        parse("a,b\n1,2\n3,4\n5,6\n", max_rows=2)
    with pytest.raises(ParseError, match="Too many columns"):
        parse("a,b,c\n1,2,3\n", max_columns=2)


def test_reads_every_worksheet_of_an_xlsx_file(tmp_path: Path) -> None:
    book = openpyxl.Workbook()
    first = book.active
    first.title = "Sales"
    first.append(["date", "units", "paid"])
    first.append([datetime(2026, 1, 5), 3, True])
    second = book.create_sheet("Costs")
    second.append(["item", "amount"])
    second.append(["rent", 1200.5])
    book.create_sheet("Blank")
    path = tmp_path / "book.xlsx"
    book.save(path)

    sales, costs = parse_file(path, "xlsx")
    assert (sales.name, sales.kinds) == ("Sales", ["date", "numeric", "boolean"])
    assert costs.frame["amount"].tolist() == [1200.5]
    assert any("empty worksheet" in w for w in sales.warnings)


def test_reads_an_old_xls_file() -> None:
    sheet = parse_file(FIXTURES / "sales.xls", "xls")[0]
    assert sheet.kinds == ["date", "categorical", "numeric"]
    assert sheet.frame["units"].tolist() == [3, 7]
