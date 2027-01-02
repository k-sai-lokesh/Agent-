import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.agents import UtcDatetime, tidy_text


class DocumentInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    file_type: str
    size_bytes: int
    page_count: int | None
    chunk_count: int
    allow_ai: bool
    embedding_model: str | None
    created_at: UtcDatetime


class Uploaded(BaseModel):
    document: DocumentInfo
    warning: str | None = None


class SearchRequest(BaseModel):
    query: str = Field(min_length=3, max_length=500)
    use_gemini: bool = False

    @field_validator("query", mode="before")
    @classmethod
    def tidy(cls, value: Any) -> Any:
        return tidy_text(value)


class PassageInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: uuid.UUID
    document: str
    page: int | None
    text: str
    score: float


class SearchResponse(BaseModel):
    method: Literal["meaning", "keywords"]
    documents: int
    passages: list[PassageInfo]
    note: str | None = None
