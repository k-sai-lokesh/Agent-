import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class DatasetSummary(BaseModel):
    id: uuid.UUID
    name: str
    file_type: str
    size_bytes: int
    created_at: datetime
    sheet_count: int
    row_count: int  # all sheets together
    column_count: int  # of the first sheet
    quality_score: float | None  # None until the dataset has been checked


class SheetInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    position: int
    name: str
    row_count: int
    column_count: int
    duplicate_row_count: int
    memory_bytes: int
    header_detected: bool
    delimiter: str | None
    encoding: str | None
    warnings: list[str]


class DatasetDetail(DatasetSummary):
    sheets: list[SheetInfo]


class DatasetPage(BaseModel):
    items: list[DatasetSummary]
    total: int
    page: int
    page_size: int


class ColumnInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    position: int
    name: str
    kind: str
    dtype: str
    missing_count: int
    unique_count: int


class SchemaResponse(BaseModel):
    sheet: int
    columns: list[ColumnInfo]
    numeric_columns: list[str]
    categorical_columns: list[str]
    date_columns: list[str]


class PreviewResponse(BaseModel):
    sheet: int
    columns: list[str]
    rows: list[list[str | int | float | bool | None]]
    total_rows: int
