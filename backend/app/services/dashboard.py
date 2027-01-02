"""Counting what one user has. Every query is filtered by the owner."""

import uuid
from datetime import datetime, time, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    AnalysisRequest,
    Dataset,
    DatasetQualityReport,
    DatasetSheet,
    Document,
    MlModel,
    Report,
)
from app.schemas.dashboard import Activity, Dashboard, Day, Quality, QualityItem, Totals

USAGE_DAYS = 14
ACTIVITY_ITEMS = 8


def _count(db: Session, model: type, user_id: uuid.UUID) -> int:
    return db.scalar(select(func.count()).select_from(model).where(model.user_id == user_id)) or 0


def _latest(db: Session, model: type, user_id: uuid.UUID) -> list:
    return list(
        db.scalars(
            select(model)
            .where(model.user_id == user_id)
            .order_by(model.created_at.desc(), model.id)
            .limit(ACTIVITY_ITEMS)
        )
    )


def _quality(db: Session, user_id: uuid.UUID) -> Quality:
    mine = (
        select(Dataset.id, Dataset.original_filename, DatasetQualityReport.score)
        .join(DatasetQualityReport, DatasetQualityReport.dataset_id == Dataset.id)
        .where(Dataset.user_id == user_id)
    )
    average, checked = db.execute(
        select(func.avg(DatasetQualityReport.score), func.count())
        .join(Dataset, Dataset.id == DatasetQualityReport.dataset_id)
        .where(Dataset.user_id == user_id)
    ).one()
    lowest = db.execute(
        mine.order_by(DatasetQualityReport.score, Dataset.original_filename).limit(5)
    )
    return Quality(
        average=None if average is None else round(average, 1),
        checked=checked,
        lowest=[QualityItem(dataset_id=i, name=name, score=score) for i, name, score in lowest],
    )


def _activity(db: Session, user_id: uuid.UUID) -> list[Activity]:
    items = [
        Activity(
            kind="upload", title=d.original_filename, detail="", at=d.created_at, dataset_id=d.id
        )
        for d in _latest(db, Dataset, user_id)
    ]
    items += [
        Activity(
            kind="question",
            title=q.question,
            detail=q.status,
            at=q.created_at,
            dataset_id=q.dataset_id,
            sheet=q.sheet,
            run_id=q.id,
        )
        for q in _latest(db, AnalysisRequest, user_id)
    ]
    items += [
        Activity(
            kind="model",
            title=f"{'Forecast' if m.kind == 'forecast' else 'Model'} for {m.target}",
            detail=m.algorithm,
            at=m.created_at,
            dataset_id=m.dataset_id,
            sheet=m.sheet,
        )
        for m in _latest(db, MlModel, user_id)
    ]
    items += [
        Activity(kind="document", title=d.filename, detail="", at=d.created_at)
        for d in _latest(db, Document, user_id)
    ]
    items += [
        Activity(
            kind="report", title=r.title, detail="", at=r.created_at,
            dataset_id=r.dataset_id, sheet=r.sheet, report_id=r.id,
        )
        for r in _latest(db, Report, user_id)
    ]
    return sorted(items, key=lambda item: item.at, reverse=True)[:ACTIVITY_ITEMS]


def _usage(db: Session, user_id: uuid.UUID, utc_offset: int) -> list[Day]:
    zone = timezone(timedelta(minutes=utc_offset))
    today = datetime.now(zone).date()
    first = today - timedelta(days=USAGE_DAYS - 1)
    asked = db.scalars(
        select(AnalysisRequest.created_at).where(
            AnalysisRequest.user_id == user_id,
            AnalysisRequest.created_at >= datetime.combine(first, time.min, zone),
        )
    )
    counts: dict = {}
    for moment in asked:
        day = moment.astimezone(zone).date()
        counts[day] = counts.get(day, 0) + 1
    days = [first + timedelta(days=offset) for offset in range(USAGE_DAYS)]
    return [Day(date=day, questions=counts.get(day, 0)) for day in days]


def build(db: Session, user_id: uuid.UUID, utc_offset: int) -> Dashboard:
    rows = db.scalar(
        select(func.sum(DatasetSheet.row_count))
        .join(Dataset, Dataset.id == DatasetSheet.dataset_id)
        .where(Dataset.user_id == user_id)
    )
    outcomes = db.execute(
        select(AnalysisRequest.status, func.count())
        .where(AnalysisRequest.user_id == user_id)
        .group_by(AnalysisRequest.status)
    )
    return Dashboard(
        totals=Totals(
            datasets=_count(db, Dataset, user_id),
            rows=rows or 0,
            questions=_count(db, AnalysisRequest, user_id),
            models=_count(db, MlModel, user_id),
            documents=_count(db, Document, user_id),
            reports=_count(db, Report, user_id),
        ),
        quality=_quality(db, user_id),
        activity=_activity(db, user_id),
        usage=_usage(db, user_id, utc_offset),
        outcomes={status: count for status, count in outcomes},
    )
