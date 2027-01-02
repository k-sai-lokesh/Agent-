"""What goes into an analytics tool and what comes out. Every tool returns the same shape,
so the screen (and later the agents and reports) can handle any of them."""

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

Level = Literal["descriptive", "diagnostic", "predictive", "prescriptive", "research"]
Cell = str | int | float | None
NumberFormat = Literal["text", "number", "integer", "percent", "p_value"]


class TableColumn(BaseModel):
    label: str
    format: NumberFormat = "text"


class ResultTable(BaseModel):
    columns: list[TableColumn]
    rows: list[list[Cell]]


class Series(BaseModel):
    name: str
    values: list[float | None]


class Chart(BaseModel):
    type: Literal["bar", "line", "matrix"]
    labels: list[str]
    series: list[Series]


class Section(BaseModel):
    """A further table or chart under a result, with its own heading."""

    title: str
    table: ResultTable | None = None
    chart: Chart | None = None


class ToolResult(BaseModel):
    tool: str
    title: str
    level: Level
    findings: list[str]  # plain sentences, written from the computed numbers
    table: ResultTable
    chart: Chart | None = None
    sections: list[Section] = []
    notes: list[str] = []  # assumptions, left-out rows and warnings
    rows_used: int
    rows_total: int
    direction: Literal["up", "down", "flat"] | None = None  # period comparisons only
    effect: float | None = None  # Cohen's d, for a two-group test


class Choice(BaseModel):
    value: str
    label: str


class FieldInfo(BaseModel):
    """One input on the screen, generated from a tool's parameter model."""

    name: str
    label: str
    type: Literal["column", "columns", "choice", "number", "flag"]
    kinds: list[str] = []  # which column types may be picked
    choices: list[Choice] = []
    default: Any = None
    required: bool


class ToolInfo(BaseModel):
    name: str
    title: str
    description: str
    level: Level
    fields: list[FieldInfo]


class RunRequest(BaseModel):
    dataset_id: uuid.UUID
    sheet: int = Field(0, ge=0)
    tool: str = Field(max_length=50)
    params: dict[str, Any] = {}
