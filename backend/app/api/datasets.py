"""Upload, browse and delete datasets. Every endpoint requires a signed-in user."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile, status

from app.api.auth import client_ip, enforce
from app.data_processing.errors import ParseError
from app.data_processing.preview import first_rows
from app.models import Dataset
from app.schemas.quality import QualityReport
from app.schemas.datasets import (
    ColumnInfo,
    DatasetDetail,
    DatasetPage,
    DatasetSummary,
    PreviewResponse,
    SchemaResponse,
    SheetInfo,
)
from app.security.dependencies import CurrentUser, Db
from app.security.rate_limit import profile_limiter, upload_limiter
from app.security.upload_limit import too_large_message
from app.services import dataset_loader, datasets, quality
from app.services.auth import audit
from app.storage.files import FileTooLarge

router = APIRouter(prefix="/api/datasets", tags=["datasets"])

Sheet = Annotated[int, Query(ge=0, description="Worksheet number, starting at 0")]


def summary(dataset: Dataset) -> DatasetSummary:
    return DatasetSummary(
        id=dataset.id,
        name=dataset.original_filename,
        file_type=dataset.file_type,
        size_bytes=dataset.size_bytes,
        created_at=dataset.created_at,
        sheet_count=len(dataset.sheets),
        row_count=sum(s.row_count for s in dataset.sheets),
        column_count=dataset.sheets[0].column_count,
        quality_score=dataset.quality.score if dataset.quality else None,
    )


def detail(dataset: Dataset) -> DatasetDetail:
    return DatasetDetail(
        **summary(dataset).model_dump(),
        sheets=[SheetInfo.model_validate(s) for s in dataset.sheets],
    )


def owned(db: Db, user_id: uuid.UUID, dataset_id: uuid.UUID) -> Dataset:
    dataset = datasets.find(db, user_id, dataset_id)
    if not dataset:
        # 404, not 403: do not reveal that another user's record exists.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dataset not found")
    return dataset


@router.post("/upload", response_model=DatasetDetail, status_code=status.HTTP_201_CREATED)
def upload(
    file: Annotated[UploadFile, File()],
    user: CurrentUser,
    request: Request,
    db: Db,
    header: Annotated[Literal["auto", "yes", "no"], Form()] = "auto",
) -> DatasetDetail:
    enforce(upload_limiter, str(user.id))
    user_id = user.id
    try:
        dataset = datasets.create(db, user_id, file.file, file.filename or "", header)
    except datasets.UnsupportedFile as error:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(error))
    except FileTooLarge:
        raise HTTPException(413, too_large_message())
    except datasets.TooManyDatasets:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Dataset limit reached. Delete one before uploading."
        )
    except ParseError as error:
        raise HTTPException(422, str(error))
    audit(db, "dataset_upload", client_ip(request), user_id)
    db.commit()
    return detail(owned(db, user_id, dataset.id))


@router.get("", response_model=DatasetPage)
def list_datasets(
    user: CurrentUser,
    db: Db,
    search: Annotated[str, Query(max_length=200)] = "",
    file_type: Literal["csv", "tsv", "xlsx", "xls"] | None = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 10,
) -> DatasetPage:
    items, total = datasets.search(db, user.id, search.strip(), file_type, page, page_size)
    return DatasetPage(
        items=[summary(d) for d in items], total=total, page=page, page_size=page_size
    )


@router.get("/{dataset_id}", response_model=DatasetDetail)
def get_dataset(dataset_id: uuid.UUID, user: CurrentUser, db: Db) -> DatasetDetail:
    return detail(owned(db, user.id, dataset_id))


@router.get("/{dataset_id}/schema", response_model=SchemaResponse)
def get_schema(
    dataset_id: uuid.UUID, user: CurrentUser, db: Db, sheet: Sheet = 0
) -> SchemaResponse:
    dataset = owned(db, user.id, dataset_id)
    if sheet >= len(dataset.sheets):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Worksheet not found")
    columns = dataset.sheets[sheet].columns

    def names(kind: str) -> list[str]:
        return [c.name for c in columns if c.kind == kind]

    return SchemaResponse(
        sheet=sheet,
        columns=[ColumnInfo.model_validate(c) for c in columns],
        numeric_columns=names("numeric"),
        categorical_columns=names("categorical") + names("boolean"),
        date_columns=names("date"),
    )


@router.get("/{dataset_id}/preview", response_model=PreviewResponse)
def get_preview(
    dataset_id: uuid.UUID,
    user: CurrentUser,
    db: Db,
    sheet: Sheet = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PreviewResponse:
    try:
        loaded = dataset_loader.load(db, dataset_id, user.id, sheet)
    except dataset_loader.DatasetNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dataset not found")
    except dataset_loader.DatasetUnreadable as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error))
    return PreviewResponse(
        sheet=sheet,
        columns=list(loaded.frame.columns),
        rows=first_rows(loaded.frame, limit),
        total_rows=len(loaded.frame),
    )


@router.get("/{dataset_id}/quality", response_model=QualityReport)
def get_quality(dataset_id: uuid.UUID, user: CurrentUser, db: Db) -> QualityReport:
    report = quality.stored(owned(db, user.id, dataset_id))
    if not report:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This dataset has not been checked yet.")
    return report


@router.post("/{dataset_id}/profile", response_model=QualityReport)
def check_quality(
    dataset_id: uuid.UUID, user: CurrentUser, request: Request, db: Db
) -> QualityReport:
    enforce(profile_limiter, str(user.id))
    user_id = user.id
    try:
        report = quality.run(db, dataset_id, user_id)
    except dataset_loader.DatasetNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dataset not found")
    except dataset_loader.DatasetUnreadable as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error))
    audit(db, "dataset_profile", client_ip(request), user_id)
    db.commit()
    return report


@router.delete("/{dataset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dataset(dataset_id: uuid.UUID, user: CurrentUser, request: Request, db: Db) -> None:
    user_id = user.id
    dataset = owned(db, user_id, dataset_id)
    audit(db, "dataset_delete", client_ip(request), user_id)
    datasets.delete(db, dataset)
    dataset_loader.forget(dataset_id)
