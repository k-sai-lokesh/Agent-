"""Quality measures, checked against numbers worked out by hand. No database needed."""

import pandas as pd
import pytest

from app.data_processing.parse import parse_file
from app.data_processing.quality import Table, percent, profile
from app.schemas.quality import SheetQuality


@pytest.fixture
def check(tmp_path):
    def run(content: str) -> SheetQuality:
        path = tmp_path / "file.csv"
        path.write_text(content, encoding="utf-8")
        sheet = parse_file(path, "csv")[0]
        return profile([Table(sheet.name, sheet.frame, sheet.kinds)]).sheets[0]

    return run


def scores(sheet: SheetQuality) -> dict[str, tuple[int, int]]:
    return {d.key: (d.problems, d.checked) for d in sheet.dimensions}


def test_clean_data_scores_exactly_100(check) -> None:
    sheet = check("a,b\n1,x\n2,y\n3,z\n")
    assert sheet.score == 100
    assert [d.score for d in sheet.dimensions] == [100, 100, 100, 100]
    assert sheet.issues == []


def test_score_is_the_product_of_the_four_measures(check) -> None:
    # 5 rows x 2 columns. 1 missing cell; row 5 repeats row 1; nothing invalid;
    # one "north" among three "North".
    sheet = check("region,units\nNorth,1\nNorth,2\nnorth,\nSouth,4\nNorth,1\n")
    assert scores(sheet) == {
        "completeness": (1, 10),
        "uniqueness": (1, 5),
        "validity": (0, 9),
        "consistency": (1, 9),
    }
    assert sheet.score == percent((9 / 10) * (4 / 5) * 1 * (8 / 9)) == 64.0
    region = sheet.columns[0]
    assert region.inconsistent_count == 1
    assert any("'North' / 'north'" in i.message for i in sheet.issues)


def test_counts_values_of_the_wrong_type_as_invalid(check) -> None:
    sheet = check("v\n" + "".join(f"{i}\n" for i in range(9)) + "oops\n")
    assert sheet.columns[0].invalid_count == 1
    assert scores(sheet)["validity"] == (1, 10)
    assert sheet.score == 90.0
    assert sheet.issues[0].severity == "high"  # 10% of the column


def test_outliers_are_reported_but_do_not_lower_the_score(check) -> None:
    values = [10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 1000]
    sheet = check("v\n" + "".join(f"{v}\n" for v in values))
    column = sheet.columns[0]
    # Q1 = 12.5, Q3 = 17.5, IQR = 5, so the limits are 5 and 25.
    assert (column.outliers.count, column.outliers.low, column.outliers.high) == (1, 5.0, 25.0)
    assert sheet.score == 100
    assert column.stats.min == 10 and column.stats.max == 1000 and column.stats.median == 15


def test_outliers_are_not_checked_when_there_is_too_little_to_go_on(check) -> None:
    assert check("v\n1\n2\n100\n").columns[0].outliers is None
    assert check("v\n" + "0\n" * 20 + "5\n").columns[0].outliers is None  # no spread


def test_flags_empty_constant_and_identifier_columns(check) -> None:
    rows = "".join(f"C{i:03},yes please,\n" for i in range(30))
    sheet = check("id,same,empty\n" + rows)
    messages = {i.column: i.message for i in sheet.issues}
    assert "identifier" in messages["id"]
    assert "same value" in messages["same"]
    assert "no values" in messages["empty"]
    assert sheet.columns[2].score == 0
    assert scores(sheet)["completeness"] == (30, 90)


def test_never_rounds_up_to_100() -> None:
    frame = pd.DataFrame({"a": pd.array(list(range(9999)) + [None], dtype="Int64")})
    assert profile([Table("t", frame, ["numeric"])]).score == 99.9


def test_worksheets_count_by_their_size() -> None:
    clean = pd.DataFrame({"a": range(30)})
    half = pd.DataFrame({"a": pd.array([1] + [None] + list(range(2, 10)), dtype="Int64")})
    report = profile([Table("big", clean, ["numeric"]), Table("small", half, ["numeric"])])
    assert [s.score for s in report.sheets] == [100, 90]
    assert report.score == percent((30 * 1 + 10 * 0.9) / 40)


def test_survives_extreme_values(check) -> None:
    sheet = check("v,d\n" + "1e308,0001-01-01\n-1e308,9999-12-31\n" * 6)
    report = profile([Table("t", pd.DataFrame({"v": [1e308, 1e308]}), ["numeric"])])
    assert report.sheets[0].columns[0].stats.mean is None  # too large to add up
    sheet.model_dump_json()
