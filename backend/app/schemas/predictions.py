"""Requests and answers of the prediction API."""

import uuid
from typing import Literal

from pydantic import BaseModel, Field

from app.ml.tools import ForecastParams, PredictParams
from app.schemas.agents import UtcDatetime
from app.schemas.analytics import ToolResult


class Target(BaseModel):
    column: str
    task: Literal["regression", "classification"]
    reason: str
    suggested: bool
    yes_no: bool


class DatasetRef(BaseModel):
    dataset_id: uuid.UUID
    sheet: int = Field(0, ge=0)


class TrainRequest(DatasetRef):
    params: PredictParams


class ForecastRequest(DatasetRef):
    params: ForecastParams


class ModelSummary(BaseModel):
    id: uuid.UUID
    dataset_id: uuid.UUID
    sheet: int
    kind: Literal["predict", "forecast"]
    target: str
    algorithm: str
    rows_used: int
    created_at: UtcDatetime


class Evaluation(BaseModel):
    algorithm: str
    is_selected: bool
    cv_score: float | None
    metrics: dict[str, float | None]


class SavedModel(ModelSummary):
    params: dict
    result: ToolResult
    evaluations: list[Evaluation]


class ModelPage(BaseModel):
    items: list[ModelSummary]
    total: int
    page: int
    page_size: int
