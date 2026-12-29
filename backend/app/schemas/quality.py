from typing import Literal

from pydantic import BaseModel

Severity = Literal["high", "medium", "low", "info"]


class Dimension(BaseModel):
    key: str
    label: str
    score: float  # 0 to 100
    problems: int
    checked: int  # score = 100 x (1 - problems / checked)


class Issue(BaseModel):
    severity: Severity
    column: str | None
    message: str


class Outliers(BaseModel):
    count: int
    low: float  # values below this are unusual
    high: float  # values above this are unusual


class NumericStats(BaseModel):
    min: float | None
    max: float | None
    mean: float | None
    median: float | None
    std: float | None


class TopValue(BaseModel):
    value: str
    count: int


class ColumnQuality(BaseModel):
    name: str
    kind: str
    score: float
    missing_count: int
    unique_count: int
    invalid_count: int
    inconsistent_count: int
    outliers: Outliers | None = None  # None: not checked for this column
    stats: NumericStats | None = None
    first_date: str | None = None
    last_date: str | None = None
    top_values: list[TopValue] = []


class SheetQuality(BaseModel):
    position: int
    name: str
    score: float
    row_count: int
    column_count: int
    dimensions: list[Dimension]
    issues: list[Issue]
    columns: list[ColumnQuality]


class QualityReport(BaseModel):
    score: float
    engine_version: int
    sheets: list[SheetQuality]
