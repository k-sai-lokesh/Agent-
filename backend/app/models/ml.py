import uuid

from sqlalchemy import JSON, Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAt


class MlModel(CreatedAt, Base):
    """A saved record of a model or forecast someone trained.

    It holds the settings and the measured results, not the fitted model: training is
    repeatable, and loading a stored model file can run code.
    """

    __tablename__ = "ml_models"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), index=True
    )
    sheet: Mapped[int]
    kind: Mapped[str] = mapped_column(String(20))  # "predict" or "forecast"
    target: Mapped[str] = mapped_column(String(300))
    algorithm: Mapped[str] = mapped_column(String(60))  # the one that was chosen
    params: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)
    rows_used: Mapped[int]

    evaluations: Mapped[list["ModelEvaluation"]] = relationship(
        cascade="all, delete-orphan", order_by="ModelEvaluation.id", passive_deletes=True
    )


class ModelEvaluation(Base):
    """How one candidate did when it was tested."""

    __tablename__ = "model_evaluations"

    id: Mapped[int] = mapped_column(primary_key=True)
    model_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ml_models.id", ondelete="CASCADE"), index=True
    )
    algorithm: Mapped[str] = mapped_column(String(60))
    is_selected: Mapped[bool]
    cv_score: Mapped[float | None] = mapped_column(Float)  # used to choose; training rows only
    metrics: Mapped[dict] = mapped_column(JSON)  # measured on rows not used to choose
