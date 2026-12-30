"""Every tool, checked against numbers worked out by hand. No database needed."""

import pandas as pd
import pytest

from app.analytics import registry
from app.analytics.common import AnalysisError, Data
from app.data_processing.parse import parse_file
from app.schemas.analytics import ToolResult


@pytest.fixture
def load(tmp_path):
    def run(content: str) -> Data:
        path = tmp_path / "file.csv"
        path.write_text(content, encoding="utf-8")
        sheet = parse_file(path, "csv")[0]
        return Data(sheet.frame, dict(zip(sheet.frame.columns, sheet.kinds)))

    return run


def run(data: Data, tool: str, **params) -> ToolResult:
    result = registry.run(tool, data, params)
    result.model_dump_json()  # must be valid JSON
    return result


def table(result: ToolResult) -> list[dict]:
    labels = [c.label for c in result.table.columns]
    return [dict(zip(labels, row)) for row in result.table.rows]


SALES = """date,region,units
2026-01-05,North,10
2026-02-10,South,20
2026-03-15,North,30
2026-04-05,North,5
2026-05-10,South,10
2026-06-30,South,
2026-06-30,North,15
"""


def test_summary(load) -> None:
    row = table(run(load("v\n2\n4\n4\n4\n5\n5\n7\n9\n"), "summary"))[0]
    assert (row["Count"], row["Sum"], row["Mean"], row["Median"], row["Mode"]) == (8, 40, 5, 4.5, 4)
    assert row["Variance"] == pytest.approx(32 / 7)
    assert (row["Min"], row["25%"], row["75%"], row["Max"]) == (2, 4, 5.5, 9)


def test_distribution_of_categories_and_numbers(load) -> None:
    data = load(SALES)
    regions = table(run(data, "distribution", column="region"))
    assert regions[0] == {"Value": "North", "Rows": 4, "Share": pytest.approx(400 / 7)}
    units = run(data, "distribution", column="units")
    assert sum(r["Rows"] for r in table(units)) == 6
    assert "1 missing" in units.notes[0]


def test_wide_numbers_are_grouped_into_ranges(load) -> None:
    result = run(load("v\n" + "".join(f"{i}\n" for i in range(500))), "distribution", column="v")
    rows = table(result)
    assert rows[0].keys() >= {"Range"} and len(rows) <= 30
    assert sum(r["Rows"] for r in rows) == 500


def test_group_by_totals_shares_and_order(load) -> None:
    data = load(SALES)
    result = run(data, "group_by", group_by="region", measure="units")
    # North 10+30+5+15 = 60, South 20+10 = 30
    assert table(result) == [
        {"region": "North", "Total units": 60, "Rows": 4, "Share of total": pytest.approx(200 / 3)},
        {"region": "South", "Total units": 30, "Rows": 2, "Share of total": pytest.approx(100 / 3)},
    ]
    assert result.rows_used == 6
    lowest = run(data, "group_by", group_by="region", measure="units", order="lowest", limit=1)
    assert [r["region"] for r in table(lowest)] == ["South"]
    counted = run(data, "group_by", group_by="region", aggregate="count")
    assert [r["Count of rows"] for r in table(counted)] == [4, 3]
    means = run(data, "group_by", group_by="region", measure="units", aggregate="mean")
    assert [r["Average units"] for r in table(means)] == [15, 15]
    assert "Share of total" not in table(means)[0]


def test_trend_by_quarter(load) -> None:
    result = run(load(SALES), "trend", date="date", measure="units", period="quarter")
    assert table(result) == [
        {"Period": "2026 Q1", "Total units": 60, "Rows": 3, "Change": None},
        {"Period": "2026 Q2", "Total units": 30, "Rows": 3, "Change": -50},
    ]


def test_trend_leaves_empty_periods_blank(load) -> None:
    data = load("d,v\n2026-01-01,1\n2026-03-01,3\n2026-04-01,4\n")
    result = run(data, "trend", date="d", measure="v")
    assert [r["Total v"] for r in table(result)] == [1, None, 3, 4]
    assert any("no rows" in n for n in result.notes)


def test_unfinished_periods_are_noticed(load) -> None:
    daily = "d,v\n" + "".join(
        f"{d.date()},1\n" for d in pd.date_range("2026-01-01", "2026-03-10")
    )
    result = run(load(daily), "trend", date="d", measure="v")
    assert any("not finished" in n for n in result.notes)
    # Monthly records dated the 1st cover their month completely.
    monthly = "d,v\n" + "".join(f"2026-{m:02}-01,{m}\n" for m in range(1, 13))
    for period in ("month", "quarter", "year"):
        notes = run(load(monthly), "trend", date="d", measure="v", period=period).notes
        assert not any("finished" in n or "partly" in n for n in notes), period


def test_compare_periods_splits_the_change_by_group(load) -> None:
    result = run(load(SALES), "compare_periods", date="date", measure="units", breakdown="region")
    assert result.findings[0] == "Total units fell 50.0%, from 60 in 2026 Q1 to 30 in 2026 Q2."
    assert "average per row from 20 to 10" in result.findings[1]
    rows = {r["region"]: r for r in table(result)}
    # North 40 -> 20, South 20 -> 10: of the fall of 30, North is 20 and South 10.
    assert rows["North"]["Change"] == -20 and rows["South"]["Change"] == -10
    assert rows["North"]["Share of the change"] == pytest.approx(200 / 3)
    assert any("not what caused it" in n for n in result.notes)


def test_compare_periods_skips_an_unfinished_month(load) -> None:
    daily = "d,v\n" + "".join(
        f"{d.date()},1\n" for d in pd.date_range("2026-01-01", "2026-03-10")
    )
    result = run(load(daily), "compare_periods", date="d", measure="v", period="month")
    assert result.title == "Total v: 2026-02 against 2026-01"
    kept = run(
        load(daily), "compare_periods", date="d", measure="v", period="month",
        skip_unfinished=False,
    )
    assert kept.title == "Total v: 2026-03 against 2026-02"


def test_correlation(load) -> None:
    data = load("a,b,c,same\n1,2,10,7\n2,4,8,7\n3,6,6,7\n4,8,5,7\n")
    result = run(data, "correlation")
    pairs = {(r["First column"], r["Second column"]): r["r"] for r in table(result)}
    assert pairs[("a", "b")] == 1.0
    assert pairs[("a", "c")] == pytest.approx(-0.990, abs=0.001)  # -8.5 / sqrt(5 x 14.75)
    assert result.chart.labels == ["a", "b", "c"]
    assert any("only one value" in n for n in result.notes)
    ranked = run(data, "correlation", method="spearman", columns=["a", "c"])
    assert table(ranked)[0]["r"] == -1.0


def test_anomalies(load) -> None:
    values = [10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 1000]
    data = load("v\n" + "".join(f"{v}\n" for v in values))
    row = table(run(data, "anomalies", column="v"))[0]
    assert (row["Data row"], row["v"], row["Ordinary from"], row["to"]) == (11, 1000, 5, 25)
    robust = run(data, "anomalies", column="v", method="robust_z")
    assert table(robust)[0]["v"] == 1000


def test_anomalies_are_judged_within_groups(load) -> None:
    cheap = "".join(f"pen,{v}\n" for v in [1, 2, 3, 1, 2, 3, 1, 2, 3, 2, 40])
    dear = "".join(f"laptop,{v}\n" for v in [500, 520, 540, 510, 530, 505, 515, 525, 535, 545])
    result = run(load("item,price\n" + cheap + dear), "anomalies", column="price", within="item")
    assert [(r["item"], r["price"]) for r in table(result)] == [("pen", 40)]


def test_compare_two_groups(load) -> None:
    data = load("g,v\n" + "".join(f"a,{v}\n" for v in range(10, 20))
                + "".join(f"b,{v}\n" for v in range(30, 40)))
    result = run(data, "compare_groups", group_by="g", measure="v")
    assert [r["Mean"] for r in table(result)] == [14.5, 34.5]
    text = " ".join(result.findings)
    assert "p < 0.001" in text and "large" in text and "unlikely" in text


def test_compare_several_similar_groups(load) -> None:
    rows = "".join(f"{g},{v}\n" for g in "abc" for v in range(10))
    result = run(load("g,v\n" + rows), "compare_groups", group_by="g", measure="v")
    assert any("One-way ANOVA: p = 1.000" in f for f in result.findings)
    assert any("does not show a clear difference" in f for f in result.findings)


@pytest.mark.parametrize(
    ("tool", "params", "message"),
    [
        ("drop_tables", {}, "Unknown analysis tool"),
        ("group_by", {"group_by": "nope", "measure": "units"}, "no column called"),
        ("group_by", {"group_by": "region", "measure": "region"}, "needs numeric"),
        ("group_by", {"group_by": "region"}, "Choose the number column"),
        ("group_by", {"group_by": "region", "measure": "units", "limit": 999}, "How many"),
        ("group_by", {"group_by": "region", "code": "import os"}, "code"),
        ("trend", {"date": "region", "measure": "units"}, "needs date"),
        ("trend", {}, "Date column"),
        ("compare_periods", {"date": "date", "measure": "units", "period": "year"}, "only one"),
        ("correlation", {}, "at least two"),
        ("anomalies", {"column": "units"}, "at least 10"),
        ("compare_groups", {"group_by": "units", "measure": "units"}, "two different"),
    ],
)
def test_refuses_what_it_cannot_answer(load, tool: str, params: dict, message: str) -> None:
    with pytest.raises(AnalysisError, match=message):
        registry.run(tool, load(SALES), params)


def test_yes_no_columns_read_as_yes_and_no(load) -> None:
    data = load("left,v\nyes,1\nno,2\nno,3\n")
    assert table(run(data, "distribution", column="left"))[0]["Value"] == "No"
    assert [r["left"] for r in table(run(data, "group_by", group_by="left", measure="v"))] == [
        "No",
        "Yes",
    ]


@pytest.mark.parametrize(
    ("tool", "params"),
    [
        ("summary", {}),
        ("group_by", {"group_by": "g", "measure": "v", "aggregate": "mean"}),
        ("compare_groups", {"group_by": "g", "measure": "v"}),
    ],
)
def test_refuses_numbers_too_large_to_calculate_with(load, tool: str, params: dict) -> None:
    data = load("g,v\n" + "a,1e308\nb,-1e308\n" * 6)
    with pytest.raises(AnalysisError, match="too large"):
        registry.run(tool, data, params)


def test_says_so_when_the_two_group_tests_disagree(load) -> None:
    # One huge value hides the difference from the t-test but not from the rank test.
    a = [*range(1, 10), 1000]
    text = "g,v\n" + "".join(f"a,{v}\n" for v in a) + "".join(f"b,{v}\n" for v in range(11, 21))
    result = registry.run("compare_groups", load(text), {"group_by": "g", "measure": "v"})
    assert "The two tests disagree, so treat any difference as uncertain." in result.findings
