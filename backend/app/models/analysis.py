import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAt


class AnalysisRequest(CreatedAt, Base):
    """One question someone asked about a dataset, and what came of it."""

    __tablename__ = "analysis_requests"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), index=True
    )
    sheet: Mapped[int]
    question: Mapped[str] = mapped_column(String(500))
    mode: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20))
    duration_ms: Mapped[float] = mapped_column(Float)
    outcome: Mapped[dict] = mapped_column(JSON)  # plan, answer, results, warnings

    steps: Mapped[list["AgentExecution"]] = relationship(
        cascade="all, delete-orphan", order_by="AgentExecution.position", passive_deletes=True
    )


class AgentExecution(Base):
    """One piece of work an agent did for a request."""

    __tablename__ = "agent_executions"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analysis_requests.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    agent: Mapped[str] = mapped_column(String(30))
    task: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(12))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[float] = mapped_column(Float)
    attempts: Mapped[int]
    summary: Mapped[str] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
