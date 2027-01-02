"""What a report holds. The PDF, Excel, CSV and JSON files are all made from this."""

import uuid
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.agents import UtcDatetime, tidy_text
from app.schemas.analytics import ResultTable, Series

FigureStyle = Literal["line", "bar", "hbar", "matrix"]
Format = Literal["pdf", "xlsx", "csv", "json"]


class Kpi(BaseModel):
    label: str
    value: str
    note: str = ""


class Figure(BaseModel):
    title: str
    style: FigureStyle
    labels: list[str]
    series: list[Series]
    note: str = ""


class Part(BaseModel):
    """A further table or chart inside a block, such as the models that were compared."""

    title: str
    table: ResultTable | None = None
    figure: Figure | None = None


class Block(BaseModel):
    """One analysis: what was found, the numbers behind it and a picture of them."""

    title: str
    agent: str
    findings: list[str]
    table: ResultTable
    figure: Figure | None = None
    parts: list[Part] = []
    rows_used: int
    rows_total: int


class ReportContent(BaseModel):
    title: str
    question: str
    dataset_name: str
    sheet_name: str
    rows: int
    columns: int
    quality_score: float | None = None
    quality_findings: list[str] = []
    planned_by: str  # "rules" or "gemini"
    kpis: list[Kpi] = []
    summary: list[str] = []
    narrative: str | None = None  # Gemini's wording, kept apart from the computed summary
    recommendations: list[str] = []
    blocks: list[Block] = []
    assumptions: list[str] = []
    limitations: list[str] = []
    method: list[str] = []  # which agent did what


class ReportSummary(BaseModel):
    id: uuid.UUID
    title: str
    dataset_id: uuid.UUID
    dataset_name: str
    sheet: int
    request_id: uuid.UUID | None
    created_at: UtcDatetime


class ReportDetail(ReportSummary):
    content: ReportContent


class ReportPage(BaseModel):
    items: list[ReportSummary]
    total: int
    page: int
    page_size: int


class ReportRequest(BaseModel):
    """Either a saved answer (`run_id`) or a whole dataset (`dataset_id`)."""

    run_id: uuid.UUID | None = None
    dataset_id: uuid.UUID | None = None
    sheet: int = Field(0, ge=0)
    title: str | None = Field(None, max_length=200)

    @field_validator("title", mode="before")
    @classmethod
    def tidy(cls, value):
        return tidy_text(value) or None
