"""The allowlist. A tool can only be run if it is listed here, with validated parameters.

Later, the language model chooses a tool name and parameters from this list. It never
writes code.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, get_args, get_origin

from pydantic import ValidationError

from app.analytics import descriptive, diagnostic
from app.analytics.common import AGGREGATES, AnalysisError, Data, Params
from app.ml import tools as ml
from app.schemas.analytics import Choice, FieldInfo, Level, ToolInfo, ToolResult


@dataclass(frozen=True)
class Tool:
    name: str
    title: str
    description: str
    level: Level
    params: type[Params]
    run: Callable[[Data, Any], ToolResult]


TOOLS: dict[str, Tool] = {
    tool.name: tool
    for tool in (
        Tool("summary", "Summary statistics", "Mean, median, spread and range of every number "
             "column.", "descriptive", descriptive.NoParams, descriptive.summary),
        Tool("distribution", "Distribution", "How often each value or range appears.",
             "descriptive", descriptive.DistributionParams, descriptive.distribution),
        Tool("group_by", "Group and rank", "Totals or averages per category, top and bottom.",
             "descriptive", descriptive.GroupParams, descriptive.group_by),
        Tool("trend", "Trend over time", "A measure per day, week, month, quarter or year.",
             "descriptive", descriptive.TrendParams, descriptive.trend),
        Tool("compare_periods", "Compare two periods", "What changed between the last two "
             "periods, and in which groups.", "diagnostic", diagnostic.CompareParams,
             diagnostic.compare_periods),
        Tool("correlation", "Correlation", "Which number columns move together.", "diagnostic",
             diagnostic.CorrelationParams, diagnostic.correlation),
        Tool("anomalies", "Unusual values", "Rows far outside the ordinary range.",
             "diagnostic", diagnostic.AnomalyParams, diagnostic.anomalies),
        Tool("compare_groups", "Test group differences", "Whether groups differ by more than "
             "chance would explain.", "diagnostic", diagnostic.GroupTestParams,
             diagnostic.compare_groups),
        Tool("predict", "Predict a column", "Trains and compares models, then tests the best "
             "one on rows it has not seen.", "predictive", ml.PredictParams, ml.predict),
        Tool("forecast", "Forecast over time", "Looks ahead, after testing several methods on "
             "past data.", "predictive", ml.ForecastParams, ml.run_forecast),
        Tool("what_if", "What if", "Changes a column by a percentage and asks trained models "
             "what follows.", "prescriptive", ml.WhatIfParams, ml.what_if),
        Tool("recommend", "Recommendations", "Actions suggested by patterns in the data, with "
             "the evidence for each.", "prescriptive", ml.RecommendParams, ml.recommendations),
    )
}

CHOICE_LABELS = {**AGGREGATES, "highest": "Highest", "lowest": "Lowest"}


def _fields(model: type[Params]) -> list[FieldInfo]:
    fields = []
    for name, field in model.model_fields.items():
        extra = field.json_schema_extra if isinstance(field.json_schema_extra, dict) else {}
        options = get_args(field.annotation) if get_origin(field.annotation) else ()
        values = [o for o in options if isinstance(o, str)]
        if extra.get("ui") in ("column", "columns"):
            kind = extra["ui"]
        elif values:
            kind = "choice"
        else:
            kind = "flag" if field.annotation is bool else "number"
        labels = extra.get("labels") or [CHOICE_LABELS.get(v, v.title()) for v in values]
        fields.append(
            FieldInfo(
                name=name,
                label=field.title or name,
                type=kind,
                kinds=list(extra.get("kinds", [])),
                choices=[Choice(value=v, label=str(t)) for v, t in zip(values, labels)]
                if kind == "choice"
                else [],
                default=None if field.is_required() else field.default,
                required=field.is_required(),
            )
        )
    return fields


def describe() -> list[ToolInfo]:
    return [
        ToolInfo(
            name=t.name,
            title=t.title,
            description=t.description,
            level=t.level,
            fields=_fields(t.params),
        )
        for t in TOOLS.values()
    ]


def run(name: str, data: Data, params: dict[str, Any]) -> ToolResult:
    tool = TOOLS.get(name)
    if not tool:
        raise AnalysisError("Unknown analysis tool.")
    try:
        checked = tool.params.model_validate(params)
    except ValidationError as error:
        first = error.errors()[0]
        key = str(first["loc"][0]) if first["loc"] else ""
        field = tool.params.model_fields.get(key)
        label = field.title if field and field.title else key[:50]
        raise AnalysisError(f"Check '{label}': {first['msg']}.") from error
    return tool.run(data, checked)
