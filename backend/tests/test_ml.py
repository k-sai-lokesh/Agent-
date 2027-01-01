"""Prediction, forecasting, what-if and recommendations. No database needed."""

import numpy as np
import pandas as pd
import pytest

from app.analytics import registry
from app.analytics.common import AnalysisError, Data
from app.ml import features, forecast, formula, libs, recommend, scenarios, supervised


def data_of(**columns) -> Data:
    frame = pd.DataFrame({name: values for name, (_, values) in columns.items()})
    return Data(frame, {name: kind for name, (kind, _) in columns.items()})


def run(data: Data, tool: str, **params):
    chosen = registry.TOOLS[tool]
    return chosen.run(data, chosen.params.model_validate(params))


@pytest.fixture(scope="module")
def shop() -> Data:
    """Revenue is units x price; each region has its own level of sales."""
    rng = np.random.default_rng(1)
    n = 400
    units = rng.integers(1, 20, n).astype(float)
    price = rng.choice([5.0, 10.0, 20.0, 50.0], n)
    return data_of(
        order_id=("numeric", np.arange(n)),
        date=("date", pd.date_range("2025-01-01", periods=n, freq="D")),
        region=("categorical", rng.choice(["North", "South", "East"], n)),
        units=("numeric", units),
        unit_price=("numeric", price),
        revenue=("numeric", units * price),
    )


@pytest.fixture(scope="module")
def customers() -> Data:
    """Customers who raise many tickets leave far more often."""
    rng = np.random.default_rng(2)
    n = 500
    tickets = rng.integers(0, 10, n).astype(float)
    months = rng.integers(1, 60, n).astype(float)
    left = rng.random(n) < np.where(tickets > 6, 0.75, 0.08)
    return data_of(
        customer_id=("text", [f"C{i:04d}" for i in range(n)]),
        tickets=("numeric", tickets),
        months=("numeric", months),
        churned=("categorical", np.where(left, "Yes", "No")),
        churn_reason=("categorical", np.where(left, "price", "stayed")),
    )


def test_targets_are_suggested_and_identifiers_refused(shop):
    options = features.target_options(shop)
    assert options[0].column == "revenue" and options[0].suggested
    assert "order_id" not in [o.column for o in options]
    with pytest.raises(AnalysisError, match="identifies rows"):
        features.target_task(shop, "order_id")


def test_too_few_rows_is_refused():
    small = data_of(x=("numeric", np.arange(20.0)), sales=("numeric", np.arange(20.0) * 2))
    with pytest.raises(AnalysisError, match="At least 50"):
        supervised.train(small, "sales")


def test_columns_that_give_the_answer_away_are_left_out(customers):
    _, built = features.build(customers, "churned")
    assert set(built.table.columns) == {"tickets", "months"}
    assert any(e.startswith("churn_reason:") for e in built.excluded)
    assert any(e.startswith("customer_id:") for e in built.excluded)


def test_classifier_finds_the_real_driver(customers):
    trained = supervised.train(customers, "churned")
    assert trained.positive == "Yes" and trained.metric == "ROC-AUC"
    assert trained.beats_baseline and trained.chosen.test["roc_auc"] > 0.75
    assert trained.importance[0][0] == "tickets"
    assert trained.risk and all(0 <= chance <= 1 for _, chance in trained.risk)
    # Only rows that have not left yet are listed as at risk.
    assert all(customers.frame.at[i, "churned"] == "No" for i, _ in trained.risk)


def test_dated_data_is_tested_on_the_latest_rows(shop):
    trained = supervised.train(shop, "revenue", ["date", "region", "units", "unit_price"])
    assert trained.inputs.order_column == "date"
    assert any("tested on the latest 80" in note for note in trained.notes)


def test_noise_is_reported_as_unpredictable():
    rng = np.random.default_rng(3)
    noise = data_of(
        a=("numeric", rng.normal(size=300)),
        b=("numeric", rng.normal(size=300)),
        sales=("numeric", rng.normal(100, 10, 300)),
    )
    result = run(noise, "predict", target="sales")
    assert result.findings[0].startswith("No model predicted 'sales' clearly better")


def test_the_same_data_gives_the_same_model(shop):
    first = supervised.train(shop, "revenue", ["units", "unit_price"], "tree")
    supervised._cache.clear()
    again = supervised.train(shop, "revenue", ["units", "unit_price"], "tree")
    assert again is not first
    assert again.chosen.test == first.chosen.test
    assert [s.key for s in again.scores] == ["baseline", "tree"]


def test_unknown_input_column_is_refused(shop):
    with pytest.raises(AnalysisError, match="cannot be used"):
        supervised.train(shop, "revenue", ["no_such_column"])


def test_formula_is_spotted(shop):
    found = formula.find(shop, "revenue")
    assert found is not None and set(found.columns) == {"units", "unit_price"}
    assert formula.find(shop, "units") is None


def test_what_if_on_a_formula_is_exact(shop):
    scenario = scenarios.what_if(shop, "revenue", [("unit_price", 10.0)])
    outcome = scenario.outcomes[0]
    assert scenario.formula and outcome.model == "Arithmetic"
    assert outcome.total_after == pytest.approx(outcome.total_before * 1.1)


def test_what_if_on_an_outcome_compares_two_models(customers):
    result = run(customers, "what_if", target="churned", column="tickets", change=-50)
    assert result.level == "prescriptive"
    assert len(result.table.rows) == 4
    before, after = result.table.rows[0][2], result.table.rows[1][2]
    assert after < before


def test_what_if_refuses_a_column_the_model_does_not_use(customers):
    with pytest.raises(AnalysisError, match="does not use 'customer_id'"):
        scenarios.what_if(customers, "churned", [("customer_id", 10.0)])


def test_second_change_needs_both_parts():
    with pytest.raises(ValueError, match="both the second column"):
        registry.TOOLS["what_if"].params.model_validate(
            {"target": "a", "column": "b", "column2": "c"}
        )


def monthly(values) -> Data:
    dates = pd.date_range("2022-01-01", periods=len(values), freq="MS")
    # A second row at each month end marks every month as complete.
    ends = dates + pd.offsets.MonthEnd(0)
    return data_of(
        date=("date", dates.append(ends)),
        sales=("numeric", np.concatenate([np.asarray(values, float), np.zeros(len(values))])),
    )


def test_forecast_follows_a_trend():
    data = monthly(100 + 10 * np.arange(36))
    result = forecast.run(data, "date", "sales", "sum", "month", 3)
    assert result.labels == ["2025-01", "2025-02", "2025-03"]
    assert result.values == pytest.approx([460, 470, 480], rel=0.02)
    assert result.beats_baseline
    assert all(low <= v <= high for low, v, high in zip(result.low, result.values, result.high))


def test_forecast_needs_enough_history():
    with pytest.raises(AnalysisError, match="at least 8"):
        forecast.run(monthly([1, 2, 3, 4, 5]), "date", "sales", "sum", "month", 3)


def test_long_horizon_is_shortened_and_said_so():
    result = forecast.run(monthly(np.arange(1, 13)), "date", "sales", "sum", "month", 24)
    assert len(result.values) == 6
    assert any("Only 6 months ahead" in note for note in result.notes)


def test_an_erratic_series_is_called_unreliable():
    rng = np.random.default_rng(4)
    data = monthly(rng.choice([1.0, 500.0], 40))
    result = run(data, "forecast", date="date", measure="sales", horizon=2)
    assert result.findings[0].startswith("This forecast is not reliable")


def test_forecast_chart_keeps_every_series_aligned():
    result = run(monthly(100 + 10 * np.arange(24)), "forecast", date="date", measure="sales")
    assert [s.name for s in result.chart.series] == ["Actual", "Forecast", "Low", "High"]
    assert all(len(s.values) == len(result.chart.labels) for s in result.chart.series)


def test_recommendations_point_at_the_group_that_churns(customers):
    found, notes, rows = recommend.recommend(customers, "churned")
    assert rows == len(customers.frame)
    assert "tickets is from" in found[0].action and found[0].action.startswith("Work first on")
    assert any("not proof" in note for note in notes)


def test_recommendations_for_a_number(shop):
    result = run(shop, "recommend", target="revenue")
    assert result.level == "prescriptive" and result.table.rows


def test_every_new_tool_result_can_be_sent_as_json(shop, customers):
    for data, tool, params in [
        (customers, "predict", {"target": "churned"}),
        (shop, "forecast", {"date": "date", "measure": "revenue"}),
        (shop, "what_if", {"target": "revenue", "column": "units", "change": 5}),
        (customers, "recommend", {"target": "churned"}),
    ]:
        assert run(data, tool, **params).model_dump_json()


def test_a_blocked_library_is_a_clear_message(monkeypatch, shop):
    def refuse(name):
        raise ImportError("DLL load failed: blocked by policy")

    supervised._cache.clear()
    monkeypatch.setattr(libs.importlib, "import_module", refuse)
    with pytest.raises(AnalysisError, match="needs scikit-learn"):
        supervised.train(shop, "revenue")
    # Forecasting still works with the simple methods.
    assert forecast.run(shop, "date", "revenue", "sum", "week", 2).values.__len__() == 2
