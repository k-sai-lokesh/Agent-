"""The four predictive and prescriptive tools, in the same shape as every other tool."""

from typing import Any, Literal

from pydantic import Field, model_validator

from app.analytics.common import (
    AnalysisError,
    Data,
    Params,
    column_field,
    fmt,
)
from app.ml import features, forecast, formula, recommend, scenarios, supervised
from app.schemas.analytics import Chart, ResultTable, Section, Series, TableColumn, ToolResult

TARGET_KINDS = ("numeric", "boolean", "categorical")


class PredictParams(Params):
    target: str = column_field("Predict", *TARGET_KINDS)
    features: list[str] = Field(
        [],
        title="Using",
        json_schema_extra={"ui": "columns", "kinds": ["numeric", "categorical", "boolean", "date"]},
    )
    algorithm: Literal[
        "auto", "linear", "ridge", "lasso", "tree", "forest", "boosting", "xgboost"
    ] = Field("auto", title="Model", json_schema_extra={"labels": list(supervised.CHOICES.values())})


class ForecastParams(Params):
    date: str = column_field("Date column", "date")
    aggregate: Literal["sum", "mean", "count"] = Field("sum", title="Calculate")
    measure: str | None = column_field("Of column", "numeric", default=None)
    period: Literal["day", "week", "month", "quarter"] = Field("month", title="Per")
    horizon: int = Field(3, ge=1, le=forecast.MAX_HORIZON, title="Periods ahead")


class WhatIfParams(Params):
    target: str = column_field("See the effect on", "numeric", "boolean", "categorical")
    column: str = column_field("Change", "numeric")
    change: float = Field(10, ge=-90, le=500, title="By percent")
    column2: str | None = column_field("And change", "numeric", default=None)
    change2: float | None = Field(None, ge=-90, le=500, title="By percent")

    @model_validator(mode="after")
    def second_change_is_complete(self) -> "WhatIfParams":
        if (self.column2 is None) != (self.change2 is None):
            raise ValueError("fill in both the second column and its percent, or neither")
        if self.column2 == self.column:
            raise ValueError("choose two different columns")
        return self


class RecommendParams(Params):
    target: str = column_field("To improve", *TARGET_KINDS)


def _number(label: str) -> TableColumn:
    return TableColumn(label=label, format="number")


def _share(value: float | None) -> float | None:
    return None if value is None else round(value * 100, 1)


def predict(data: Data, params: PredictParams) -> ToolResult:
    trained = supervised.train(data, params.target, params.features or None, params.algorithm)
    findings = []
    if not trained.beats_baseline:
        findings.append(
            f"No model predicted '{params.target}' clearly better than guessing. Do not rely "
            "on these predictions."
        )
    findings.append(
        f"{trained.chosen.name} was chosen to predict '{params.target}' from "
        f"{len(trained.inputs.table.columns)} input(s)."
    )
    findings.append(supervised.describe_score(trained))
    if trained.error_band is not None:
        findings.append(f"8 in 10 predictions were within {fmt(trained.error_band)}.")
    elif trained.positive:
        test = trained.chosen.test
        findings.append(
            f"Of the rows it flagged as {trained.positive}, {test['precision']:.0%} really were; "
            f"it found {test['recall']:.0%} of all of them."
        )
    if trained.importance:
        top = ", ".join(f"{n} ({s:.0%})" for n, s in trained.importance[:3])
        findings.append(f"What the model relies on most: {top}.")

    notes = list(trained.notes)
    known = formula.find(data, params.target)
    if known:
        notes = [n for n in notes if not n.startswith("The test result is suspiciously")]
        notes.insert(0, f"In your data, {params.target} equals {known.text}. A model here mostly "
                        "relearns that sum; to look ahead in time, use a forecast instead.")

    regression = trained.task == "regression"
    measures = (
        ["mae", "rmse", "r2"] if regression
        else ["accuracy", "precision", "recall", "f1", "roc_auc"]
    )
    headings = {"mae": "MAE", "rmse": "RMSE", "r2": "R²", "accuracy": "Accuracy",
                "precision": "Precision", "recall": "Recall", "f1": "F1", "roc_auc": "ROC-AUC"}
    table = ResultTable(
        columns=[TableColumn(label="Model"), _number(f"Cross-check {trained.metric}")]
        + [_number(f"Test {headings[m]}") for m in measures]
        + [TableColumn(label="Chosen")],
        rows=[
            [s.name, s.cv, *[s.test[m] for m in measures],
             "Yes" if s.key == trained.chosen.key else ""]
            for s in trained.scores
        ],
    )

    sections = []
    if trained.importance:
        shown = trained.importance[:10]
        sections.append(Section(title="What drives the predictions", chart=Chart(
            type="bar",
            labels=[n for n, _ in shown],
            series=[Series(name="Share of influence (%)", values=[_share(s) for _, s in shown])],
        )))
    if regression:
        sections.append(Section(title="Some test rows: real and predicted", table=ResultTable(
            columns=[_number("Real"), _number("Predicted"), _number("Difference")],
            rows=[[a, p, p - a] for a, p, _ in trained.examples],
        )))
    elif trained.risk:
        identifier = next(
            (c for c in data.frame.columns if features._is_identifier(data, c)), None
        )
        sections.append(Section(
            title=f"Rows most likely to become {trained.positive}",
            table=ResultTable(
                columns=[TableColumn(label=identifier or "Row in file"),
                         TableColumn(label="Chance (%)", format="number")],
                rows=[
                    [str(data.frame.at[i, identifier]) if identifier else str(int(i) + 2),
                     _share(chance)]
                    for i, chance in trained.risk
                ],
            ),
        ))
    return ToolResult(
        tool="predict", title=f"Predict {params.target}", level="predictive", findings=findings,
        table=table, sections=sections, notes=notes, rows_used=trained.rows_used,
        rows_total=len(data.frame),
    )


def run_forecast(data: Data, params: ForecastParams) -> ToolResult:
    if params.aggregate != "count" and not params.measure:
        raise AnalysisError("Choose the number column to measure.")
    result = forecast.run(
        data, params.date, params.measure, params.aggregate, params.period, params.horizon
    )
    first, last = result.labels[0], result.labels[-1]
    findings = []
    if result.chosen.mape is not None and result.chosen.mape > 50:
        findings.append(
            f"This forecast is not reliable: past tests missed by {result.chosen.mape:.0f}% on "
            "average. Try a longer period, such as week or month."
        )
    elif not result.beats_baseline:
        findings.append("No method clearly beat repeating the last value, so treat this with care.")
    findings.append(
        f"{result.measure} is forecast at {fmt(result.values[0])} for {first}"
        + (f" and {fmt(result.values[-1])} for {last}." if len(result.values) > 1 else ".")
    )
    findings.append(forecast.describe_score(result))

    recent = result.history[-36:]
    labels = result.history_labels[-len(recent):] + result.labels
    gap = [None] * len(recent)
    empty = [None] * len(result.labels)
    chart = Chart(type="line", labels=labels, series=[
        Series(name="Actual", values=recent + empty),
        Series(name="Forecast", values=gap[:-1] + [recent[-1]] + result.values),
        Series(name="Low", values=gap + result.low),
        Series(name="High", values=gap + result.high),
    ])
    table = ResultTable(
        columns=[TableColumn(label="Period"), _number("Forecast"), _number("Low"), _number("High")],
        rows=[list(r) for r in zip(result.labels, result.values, result.low, result.high)],
    )
    comparison = Section(title="Methods compared on past data", table=ResultTable(
        columns=[TableColumn(label="Method"), _number("MAE"), _number("RMSE"),
                 _number("Error (%)"), TableColumn(label="Chosen")],
        rows=[[s.name, s.mae, s.rmse, s.mape, "Yes" if s.name == result.chosen.name else ""]
              for s in result.scores],
    ))
    return ToolResult(
        tool="forecast", title=f"Forecast {result.measure} per {params.period}",
        level="predictive", findings=findings, table=table, chart=chart, sections=[comparison],
        notes=result.notes, rows_used=result.rows_used, rows_total=len(data.frame),
    )


def what_if(data: Data, params: WhatIfParams) -> ToolResult:
    changes = [(params.column, params.change)]
    if params.column2 is not None and params.change2 is not None:
        changes.append((params.column2, params.change2))
    scenario = scenarios.what_if(data, params.target, changes)
    trained = scenario.trained
    described = " and ".join(f"{c} {'+' if p >= 0 else ''}{p:g}%" for c, p in changes)
    main = scenario.outcomes[0]
    findings = []
    if not trained.beats_baseline and not scenario.formula:
        findings.append(f"No model predicts '{params.target}' better than guessing, so this "
                        "what-if means little.")

    if trained.task == "regression":
        def moved(o: scenarios.Outcome) -> str:
            change = 100 * (o.total_after - o.total_before) / abs(o.total_before or 1)
            return (f"total {params.target} goes from {fmt(o.total_before)} to "
                    f"{fmt(o.total_after)} ({change:+.1f}%)")

        columns = [_number("Average predicted"), _number("Total predicted")]
        rows = lambda o: [(o.before, o.total_before), (o.after, o.total_after)]  # noqa: E731
    else:
        def moved(o: scenarios.Outcome) -> str:
            return (f"the predicted share of {params.target} = {trained.positive} goes from "
                    f"{o.before:.1%} to {o.after:.1%}")

        columns = [_number("Predicted share (%)"), _number("Predicted rows")]
        rows = lambda o: [(_share(o.before), o.total_before), (_share(o.after), o.total_after)]  # noqa: E731

    if scenario.formula:
        findings.append(f"In your data, {params.target} equals {scenario.formula}, so this is "
                        "arithmetic rather than a model's guess.")
        findings.append(f"With {described}, {moved(main)}.")
    else:
        findings.append(f"With {described}, {moved(main)}, according to {main.model.lower()}.")
    for other in scenario.outcomes[1:]:
        findings.append(f"A second model, {other.model.lower()}, says {moved(other)}. The gap "
                        "between the two shows how unsure this is.")
    table = ResultTable(
        columns=[TableColumn(label="Model"), TableColumn(label="Scenario"), *columns],
        rows=[
            [o.model, label, *values]
            for o in scenario.outcomes
            for label, values in zip(("As things are", "With the change"), rows(o))
        ],
    )
    return ToolResult(
        tool="what_if", title=f"What if {described}?", level="prescriptive", findings=findings,
        table=table, notes=scenario.notes, rows_used=len(trained.inputs.table),
        rows_total=len(data.frame),
    )


def recommendations(data: Data, params: RecommendParams) -> ToolResult:
    found, notes, rows = recommend.recommend(data, params.target)
    findings = [f"{r.action}. {r.evidence}" for r in found[:3]] or [
        "Nothing in this data stands out enough to recommend an action."
    ]
    table = ResultTable(
        columns=[TableColumn(label="Priority", format="integer"), TableColumn(label="Action"),
                 TableColumn(label="What was seen"), TableColumn(label="What it could be worth"),
                 TableColumn(label="Confidence")],
        rows=[[i, r.action, r.evidence, r.value, r.confidence] for i, r in enumerate(found, 1)],
    )
    return ToolResult(
        tool="recommend", title=f"Recommendations for {params.target}", level="prescriptive",
        findings=findings, table=table, notes=notes, rows_used=rows, rows_total=len(data.frame),
    )
