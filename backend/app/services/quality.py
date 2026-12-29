"""Run, store and read dataset quality reports."""

import uuid

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.data_processing.quality import ENGINE_VERSION, Table, profile
from app.models import Dataset, DatasetQualityReport
from app.schemas.quality import QualityReport
from app.services import dataset_loader


def stored(dataset: Dataset) -> QualityReport | None:
    """The saved report, unless there is none or it was made by an older set of rules."""
    saved = dataset.quality
    if not saved or saved.engine_version != ENGINE_VERSION:
        return None
    return QualityReport.model_validate(saved.report)


def run(db: Session, dataset_id: uuid.UUID, user_id: uuid.UUID) -> QualityReport:
    """Check the stored file again and save the result. Ownership is checked by the loader."""
    first = dataset_loader.load(db, dataset_id, user_id)
    loaded = [first] + [
        dataset_loader.load(db, dataset_id, user_id, sheet)
        for sheet in range(1, len(first.dataset.sheets))
    ]
    report = profile(
        [
            Table(item.sheet.name, item.frame, [c.kind for c in item.sheet.columns])
            for item in loaded
        ]
    )
    values = {
        "score": report.score,
        "engine_version": report.engine_version,
        "report": report.model_dump(mode="json"),
    }
    # One statement, so two checks at the same moment cannot collide.
    db.execute(
        insert(DatasetQualityReport)
        .values(dataset_id=dataset_id, **values)
        .on_conflict_do_update(
            index_elements=["dataset_id"], set_=values | {"created_at": func.now()}
        )
    )
    return report
