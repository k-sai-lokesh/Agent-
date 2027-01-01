"""Run an approved analytics tool on one of your datasets."""

import uuid

from fastapi import APIRouter, HTTPException, status
from sqlalchemy.orm import Session

from app.analytics import registry
from app.analytics.common import AnalysisError, Data
from app.api.auth import enforce
from app.schemas.analytics import RunRequest, ToolInfo, ToolResult
from app.security.dependencies import CurrentUser, Db
from app.security.rate_limit import analytics_limiter
from app.services import dataset_loader

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def load_data(db: Session, user_id: uuid.UUID, dataset_id: uuid.UUID, sheet: int) -> Data:
    """One sheet of the user's own dataset, or the right HTTP error."""
    try:
        # The loader checks that the dataset belongs to this user.
        loaded = dataset_loader.load(db, dataset_id, user_id, sheet)
    except dataset_loader.DatasetNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dataset not found")
    except dataset_loader.DatasetUnreadable as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error))
    return Data(loaded.frame, {c.name: c.kind for c in loaded.sheet.columns})


@router.get("/tools", response_model=list[ToolInfo])
def tools(_: CurrentUser) -> list[ToolInfo]:
    return registry.describe()


@router.post("/run", response_model=ToolResult)
def run(body: RunRequest, user: CurrentUser, db: Db) -> ToolResult:
    enforce(analytics_limiter, str(user.id))
    data = load_data(db, user.id, body.dataset_id, body.sheet)
    try:
        return registry.run(body.tool, data, body.params)
    except AnalysisError as error:
        raise HTTPException(422, str(error))
