import uuid

from sqlalchemy import JSON, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAt


class Report(CreatedAt, Base):
    """A saved report. Its files are made from `content` when they are downloaded."""

    __tablename__ = "reports"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # A report repeats the dataset's contents, so it is deleted with the dataset.
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), index=True
    )
    request_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("analysis_requests.id", ondelete="SET NULL"), index=True
    )
    sheet: Mapped[int]
    title: Mapped[str] = mapped_column(String(500))
    dataset_name: Mapped[str] = mapped_column(String(200))
    content: Mapped[dict] = mapped_column(JSON)
