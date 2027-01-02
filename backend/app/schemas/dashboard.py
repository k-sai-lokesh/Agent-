"""The figures on the dashboard. Every one is counted from the user's own records."""

import datetime as dt
import uuid
from typing import Literal

from pydantic import BaseModel

from app.schemas.agents import UtcDatetime


class Totals(BaseModel):
    datasets: int
    rows: int
    questions: int
    models: int  # forecasts and predictions trained
    documents: int
    reports: int


class QualityItem(BaseModel):
    dataset_id: uuid.UUID
    name: str
    score: float


class Quality(BaseModel):
    average: float | None
    checked: int
    lowest: list[QualityItem]


class Activity(BaseModel):
    kind: Literal["upload", "question", "model", "document", "report"]
    title: str
    detail: str
    at: UtcDatetime
    dataset_id: uuid.UUID | None = None
    sheet: int = 0
    run_id: uuid.UUID | None = None
    report_id: uuid.UUID | None = None


class Day(BaseModel):
    date: dt.date
    questions: int


class Dashboard(BaseModel):
    totals: Totals
    quality: Quality
    activity: list[Activity]
    usage: list[Day]  # oldest first, today last, in the viewer's time zone
    outcomes: dict[str, int]  # how questions ended
