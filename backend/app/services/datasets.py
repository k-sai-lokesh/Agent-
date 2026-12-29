"""Creating, listing and deleting datasets. Every query is filtered by the owner."""

import logging
import uuid
from pathlib import Path
from typing import BinaryIO

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.data_processing.errors import ParseError
from app.data_processing.parse import ParsedSheet, clean_name, parse_file
from app.data_processing.quality import Table, profile
from app.models import Dataset, DatasetColumn, DatasetQualityReport, DatasetSheet
from app.storage import files

logger = logging.getLogger("agentiq.datasets")

ZIP_MAGIC = b"PK\x03\x04"
XLS_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
FILE_TYPES = ("csv", "tsv", "xlsx", "xls")


class UnsupportedFile(Exception):
    pass


class TooManyDatasets(Exception):
    pass


def display_name(filename: str) -> str:
    # Keep only the last part, whichever slash the browser's system uses.
    name = filename.replace("\\", "/").rsplit("/", 1)[-1]
    return clean_name(name) or "dataset"


def file_type_of(name: str) -> str:
    suffix = Path(name).suffix.lower().removeprefix(".")
    if suffix not in FILE_TYPES:
        raise UnsupportedFile("Choose a .csv, .tsv, .xlsx or .xls file.")
    return suffix


def _check_content(path: Path, file_type: str) -> None:
    """The extension must match what is really inside the file."""
    with path.open("rb") as file:
        start = file.read(8)
    if file_type == "xlsx" and not start.startswith(ZIP_MAGIC):
        raise UnsupportedFile("This file is not really an .xlsx workbook.")
    if file_type == "xls" and not start.startswith(XLS_MAGIC):
        raise UnsupportedFile("This file is not really an .xls workbook.")
    if file_type in ("csv", "tsv") and start.startswith((ZIP_MAGIC, XLS_MAGIC)):
        raise UnsupportedFile("This looks like an Excel file. Upload it as .xlsx or .xls.")


def _sheet_record(position: int, sheet: ParsedSheet) -> DatasetSheet:
    frame = sheet.frame
    record = DatasetSheet(
        position=position,
        name=sheet.name,
        row_count=len(frame),
        column_count=len(frame.columns),
        duplicate_row_count=int(frame.duplicated().sum()),
        memory_bytes=int(frame.memory_usage(deep=True).sum()),
        header_detected=sheet.header_detected,
        delimiter=sheet.delimiter,
        encoding=sheet.encoding,
        warnings=sheet.warnings,
    )
    record.columns = [
        DatasetColumn(
            position=index,
            name=name,
            kind=sheet.kinds[index],
            dtype=str(frame[name].dtype),
            missing_count=int(frame[name].isna().sum()),
            unique_count=int(frame[name].nunique()),
        )
        for index, name in enumerate(frame.columns)
    ]
    return record


def count(db: Session, user_id: uuid.UUID) -> int:
    return db.scalar(select(func.count(Dataset.id)).where(Dataset.user_id == user_id)) or 0


def create(
    db: Session, user_id: uuid.UUID, source: BinaryIO, filename: str, header_mode: str
) -> Dataset:
    """Validate, parse and store an upload. Commits; leaves no file behind on failure."""
    settings = get_settings()
    name = display_name(filename)
    file_type = file_type_of(name)
    if count(db, user_id) >= settings.max_datasets_per_user:
        raise TooManyDatasets

    temporary, size = files.save_temporary(source, settings.max_upload_size)
    stored: Path | None = None
    try:
        if size == 0:
            raise ParseError("The file is empty.")
        _check_content(temporary, file_type)
        sheets = parse_file(temporary, file_type, header_mode)

        dataset = Dataset(
            id=uuid.uuid4(),
            user_id=user_id,
            original_filename=name,
            file_type=file_type,
            size_bytes=size,
            header_mode=header_mode,
        )
        dataset.sheets = [_sheet_record(i, sheet) for i, sheet in enumerate(sheets)]
        report = profile([Table(s.name, s.frame, s.kinds) for s in sheets])
        dataset.quality = DatasetQualityReport(
            score=report.score,
            engine_version=report.engine_version,
            report=report.model_dump(mode="json"),
        )
        stored = files.stored_path(user_id, dataset.id, file_type)
        files.move_into_place(temporary, stored)
        db.add(dataset)
        db.commit()
    except BaseException:
        db.rollback()
        if stored:
            stored.unlink(missing_ok=True)
        raise
    finally:
        temporary.unlink(missing_ok=True)
    return dataset


def find(db: Session, user_id: uuid.UUID, dataset_id: uuid.UUID) -> Dataset | None:
    return db.scalar(
        select(Dataset)
        .where(Dataset.id == dataset_id, Dataset.user_id == user_id)
        .options(selectinload(Dataset.sheets).selectinload(DatasetSheet.columns))
    )


def search(
    db: Session,
    user_id: uuid.UUID,
    text: str,
    file_type: str | None,
    page: int,
    page_size: int,
) -> tuple[list[Dataset], int]:
    conditions = [Dataset.user_id == user_id]
    if text:
        # autoescape: % and _ typed by the user are ordinary characters.
        conditions.append(Dataset.original_filename.icontains(text, autoescape=True))
    if file_type:
        conditions.append(Dataset.file_type == file_type)
    total = db.scalar(select(func.count(Dataset.id)).where(*conditions)) or 0
    items = db.scalars(
        select(Dataset)
        .where(*conditions)
        .options(
            selectinload(Dataset.sheets),
            # The list only needs the number, not the whole report.
            selectinload(Dataset.quality).load_only(DatasetQualityReport.score),
        )
        .order_by(Dataset.created_at.desc(), Dataset.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return list(items), total


def delete(db: Session, dataset: Dataset) -> None:
    path = files.stored_path(dataset.user_id, dataset.id, dataset.file_type)
    db.delete(dataset)
    db.commit()
    # After the commit, so a failed delete never leaves a record without its file.
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.exception("Could not remove a deleted dataset's file")
