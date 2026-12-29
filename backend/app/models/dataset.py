import uuid

from sqlalchemy import JSON, BigInteger, Float, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAt


class Dataset(CreatedAt, Base):
    """One uploaded file."""

    __tablename__ = "datasets"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # The name the user's file had. Shown on screen; never used as a path.
    original_filename: Mapped[str] = mapped_column(String(200))
    file_type: Mapped[str] = mapped_column(String(5))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    header_mode: Mapped[str] = mapped_column(String(4))

    sheets: Mapped[list["DatasetSheet"]] = relationship(
        cascade="all, delete-orphan", order_by="DatasetSheet.position", passive_deletes=True
    )
    quality: Mapped["DatasetQualityReport | None"] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )


class DatasetSheet(Base):
    """One table inside a file. A CSV file has exactly one."""

    __tablename__ = "dataset_sheets"
    __table_args__ = (UniqueConstraint("dataset_id", "position"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    name: Mapped[str] = mapped_column(String(100))
    row_count: Mapped[int]
    column_count: Mapped[int]
    duplicate_row_count: Mapped[int]
    memory_bytes: Mapped[int] = mapped_column(BigInteger)
    header_detected: Mapped[bool]
    delimiter: Mapped[str | None] = mapped_column(String(1))
    encoding: Mapped[str | None] = mapped_column(String(20))
    warnings: Mapped[list[str]] = mapped_column(JSON)

    columns: Mapped[list["DatasetColumn"]] = relationship(
        cascade="all, delete-orphan", order_by="DatasetColumn.position", passive_deletes=True
    )


class DatasetColumn(Base):
    __tablename__ = "dataset_columns"
    __table_args__ = (UniqueConstraint("sheet_id", "position"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    sheet_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("dataset_sheets.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    name: Mapped[str] = mapped_column(String(210))
    kind: Mapped[str] = mapped_column(String(20))
    dtype: Mapped[str] = mapped_column(String(40))
    missing_count: Mapped[int]
    unique_count: Mapped[int]


class DatasetQualityReport(CreatedAt, Base):
    """The latest quality check of a dataset. Checking again replaces it."""

    __tablename__ = "dataset_quality_reports"

    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), primary_key=True
    )
    score: Mapped[float] = mapped_column(Float)
    engine_version: Mapped[int]
    report: Mapped[dict] = mapped_column(JSON)
