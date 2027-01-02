"""The rule-based reading of questions."""

import pytest

from app.agents.planner import (
    Column, full_report, only_report, plan, suggestions, wants_report,
)

SALES = [
    Column("date", "date", 700),
    Column("region", "categorical", 4),
    Column("category", "categorical", 3),
    Column("product", "categorical", 6),
    Column("units", "numeric", 20),
    Column("unit_price", "numeric", 900),
    Column("discount_pct", "numeric", 4),
    Column("revenue", "numeric", 1900),
]
CHURN = [
    Column("customer_id", "text", 1200),
    Column("tenure_months", "numeric", 72),
    Column("plan", "categorical", 3),
    Column("monthly_charge", "numeric", 300),
    Column("support_tickets", "numeric", 8),
    Column("churned", "boolean", 2),
]


def tools(question: str, columns=SALES) -> list[str]:
    return [t.tool for t in plan(question, columns, 1200).tasks]


def params(question: str, tool: str, columns=SALES) -> dict:
    return next(t.params for t in plan(question, columns, 1200).tasks if t.tool == tool)


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Give me the complete dataset overview.", ["summary", "distribution", "trend"]),
        ("What are the top five products?", ["group_by"]),
        ("Which category generates the most revenue?", ["group_by"]),
        ("Why did revenue decrease?", ["compare_periods", "trend"]),
        ("Compare the last two quarters.", ["compare_periods"]),
        ("Find unusual transactions.", ["anomalies"]),
        ("Show the monthly revenue trend", ["trend"]),
        ("Which month had the highest revenue?", ["trend"]),
        ("What is the total revenue?", ["summary"]),
        ("Compare revenue between regions", ["group_by", "compare_groups"]),
        ("What affects revenue?", ["correlation"]),
        ("distribution of units", ["distribution"]),
        ("How many orders per category?", ["group_by"]),
    ],
)
def test_reads_a_question(question: str, expected: list[str]) -> None:
    assert tools(question) == expected


def test_takes_the_columns_and_sizes_from_the_question() -> None:
    assert params("Show me the worst 3 products by units", "group_by") == {
        "group_by": "product", "aggregate": "sum", "measure": "units", "order": "lowest",
        "limit": 3,
    }
    assert params("Top five products", "group_by")["limit"] == 5
    assert params("average units per region", "group_by")["aggregate"] == "mean"
    assert params("revenue by discount", "group_by")["group_by"] == "discount_pct"
    assert params("Average monthly charge by plan", "group_by", CHURN) == {
        "group_by": "plan", "aggregate": "mean", "measure": "monthly_charge", "order": "highest",
        "limit": 10,
    }
    assert params("How did sales change last month?", "compare_periods")["period"] == "month"


def test_states_every_choice_the_question_did_not_make() -> None:
    result = plan("How did sales change?", SALES, 1200)
    assert result.assumptions == [
        "I read 'sales' as the column 'revenue'.",
        "You did not say which periods, so I compared quarters.",
        "You did not name a grouping column, so I used 'category'.",
    ]


def test_does_not_swap_in_another_measure_for_one_that_is_missing() -> None:
    result = plan("Why did profit fall?", SALES, 1200)
    assert result.tasks == []
    assert result.notes == ["This dataset has no column for 'profit'."]


@pytest.mark.parametrize("question", ["Which factors influence customer churn?",
                                      "Why are customers churning?"])
def test_tests_each_number_column_against_the_outcome_asked_about(question: str) -> None:
    result = plan(question, CHURN, 1200)
    assert [(t.params["group_by"], t.params["measure"]) for t in result.tasks] == [
        ("churned", "tenure_months"),
        ("churned", "monthly_charge"),
        ("churned", "support_tickets"),
    ]
    assert result.notes == ["Only number columns were tested as factors, not category columns."]


@pytest.mark.parametrize(
    ("question", "measure", "period", "ahead"),
    [
        ("Predict next month's sales.", "revenue", "month", 1),
        ("Predict revenue for the next three months", "revenue", "month", 3),
        ("Forecast units next quarter", "units", "month", 3),
        ("What will revenue be next year?", "revenue", "month", 12),
        ("Forecast weekly units for the next 8 weeks", "units", "week", 8),
    ],
)
def test_reads_how_far_ahead_to_forecast(question, measure, period, ahead) -> None:
    assert tools(question) == ["forecast"]
    assert params(question, "forecast") == {
        "date": "date", "aggregate": "sum", "measure": measure, "period": period, "horizon": ahead,
    }


@pytest.mark.parametrize(
    "question",
    ["Which customers are likely to churn?", "Who is likely to churn?", "Predict churn"],
)
def test_predicts_an_outcome_row_by_row(question: str) -> None:
    assert params(question, "predict", CHURN) == {"target": "churned"}


def test_uses_only_the_inputs_named() -> None:
    assert params("Predict revenue based on region and units", "predict") == {
        "target": "revenue", "features": ["region", "units"],
    }


@pytest.mark.parametrize(
    ("question", "columns", "expected"),
    [
        ("What happens to revenue if product prices increase by 10%?", SALES,
         {"target": "revenue", "column": "unit_price", "change": 10.0}),
        ("If we increase unit price by 10% and reduce units by 5%, what happens to revenue?", SALES,
         {"target": "revenue", "column": "unit_price", "change": 10.0,
          "column2": "units", "change2": -5.0}),
        ("What if quantity drops 20 percent?", SALES,
         {"target": "revenue", "column": "units", "change": -20.0}),
        ("What happens to churn if support tickets drop by 50%?", CHURN,
         {"target": "churned", "column": "support_tickets", "change": -50.0}),
        ("What if support tickets are halved?", CHURN,
         {"target": "churned", "column": "support_tickets", "change": -50.0}),
    ],
)
def test_reads_a_what_if(question, columns, expected) -> None:
    assert tools(question, columns) == ["what_if"]
    assert params(question, "what_if", columns) == expected


def test_a_what_if_without_an_amount_asks_for_one() -> None:
    result = plan("What if we raise prices?", SALES, 1200)
    assert result.tasks == []
    assert "percentage" in result.notes[0]


def test_reads_a_request_for_advice() -> None:
    assert params("How can we reduce churn?", "recommend", CHURN) == {"target": "churned"}
    assert params("Which region should we focus on?", "recommend") == {"target": "revenue"}
    assert tools("Why did revenue fall and what should we do?") == [
        "compare_periods", "trend", "recommend",
    ]


@pytest.mark.parametrize(
    "question", ["Recommend ways to improve profitability.", "Forecast profit for next year"]
)
def test_does_not_look_ahead_with_a_stand_in_column(question: str) -> None:
    result = plan(question, SALES, 1200)
    assert result.tasks == []
    assert "no column for 'profit" in result.notes[0]


def test_cannot_forecast_without_dates() -> None:
    result = plan("Forecast monthly charge for next month", CHURN, 1200)
    assert result.tasks == []
    assert result.notes == ["This dataset has no date column, so the future cannot be forecast."]


def test_answers_every_part_of_a_mixed_question() -> None:
    result = plan("Give me an overview, predict revenue and recommend improvements", SALES, 1200)
    assert [t.tool for t in result.tasks] == [
        "summary", "distribution", "trend", "forecast", "recommend",
    ]
    assert [t.agent for t in result.tasks][3:] == ["predictive", "prescriptive"]


def test_a_request_for_a_report_alone_plans_the_whole_dataset() -> None:
    assert only_report("Generate a complete business report", SALES, 1200)
    assert only_report("Export this as a PDF", SALES, 1200)
    planned = full_report(SALES, 1200)
    assert planned.report
    assert [t.tool for t in planned.tasks] == [
        "summary", "trend", "compare_periods", "group_by", "correlation", "anomalies",
        "forecast", "recommend",
    ]


def test_a_report_about_something_keeps_that_subject() -> None:
    question = "Rank region by revenue and export it as a PDF"
    assert wants_report(question, SALES, 1200)
    assert not only_report(question, SALES, 1200)
    assert tools(question) == ["group_by"]


def test_a_report_only_uses_what_the_columns_allow() -> None:
    planned = full_report([Column("name", "text", 1200)], 1200)
    assert planned.tasks == []


def test_a_column_called_downloads_is_not_a_request_for_a_file() -> None:
    columns = [Column("app", "categorical", 5), Column("downloads", "numeric", 900)]
    assert not wants_report("Which app has the most downloads?", columns, 1200)


@pytest.mark.parametrize("question", ["hello there", "What is the weather today?", "asdf qwerty"])
def test_does_not_guess(question: str) -> None:
    assert tools(question) == []


def test_needs_dates_to_compare_periods() -> None:
    result = plan("Compare the last two quarters", CHURN, 1200)
    assert result.tasks == []
    assert "This dataset has no date column, so periods cannot be compared." in result.notes


@pytest.mark.parametrize("columns", [SALES, CHURN, [Column("name", "text", 1200)]])
def test_every_suggested_question_can_be_answered(columns: list[Column]) -> None:
    for question in suggestions(columns, 1200):
        if columns[0].name == "name":
            continue  # nothing to analyse in a single column of names
        assert tools(question, columns), question


def test_does_not_plan_steps_that_cannot_work() -> None:
    assert tools("Is there a significant difference in tenure by customer id?", CHURN) == [
        "group_by"
    ]
    assert params("distribution of units by date", "distribution") == {"column": "units"}
