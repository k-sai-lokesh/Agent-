"""Train models, forecast, and read back what was measured."""

import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, status

from app.analytics.common import AnalysisError
from app.api.analytics import load_data
from app.api.auth import client_ip, enforce
from app.ml import features
from app.schemas.predictions import (
    ForecastRequest,
    ModelPage,
    SavedModel,
    Target,
    TrainRequest,
)
from app.security.dependencies import CurrentUser, Db
from app.security.rate_limit import analytics_limiter, training_limiter
from app.services import predictions
from app.services.auth import audit

router = APIRouter(prefix="/api/predictions", tags=["predictions"])


@router.get("/targets", response_model=list[Target])
def targets(
    dataset_id: uuid.UUID, user: CurrentUser, db: Db, sheet: Annotated[int, Query(ge=0)] = 0
) -> list[Target]:
    """Columns that can be predicted, the likeliest first, each with the reason."""
    enforce(analytics_limiter, str(user.id))
    data = load_data(db, user.id, dataset_id, sheet)
    return [Target.model_validate(o, from_attributes=True) for o in features.target_options(data)]


def _create(
    body: TrainRequest | ForecastRequest, user: CurrentUser, request: Request, db: Db
) -> SavedModel:
    user_id = user.id
    enforce(training_limiter, str(user_id))
    data = load_data(db, user_id, body.dataset_id, body.sheet)
    try:
        record = predictions.create(db, user_id, body.dataset_id, body.sheet, data, body.params)
    except AnalysisError as error:
        raise HTTPException(422, str(error))
    audit(db, "model_trained", client_ip(request), user_id)
    db.commit()
    return predictions.detail(record)


@router.post("/train", response_model=SavedModel, status_code=status.HTTP_201_CREATED)
def train(body: TrainRequest, user: CurrentUser, request: Request, db: Db) -> SavedModel:
    return _create(body, user, request, db)


@router.post("/forecast", response_model=SavedModel, status_code=status.HTTP_201_CREATED)
def make_forecast(
    body: ForecastRequest, user: CurrentUser, request: Request, db: Db
) -> SavedModel:
    return _create(body, user, request, db)


@router.get("/models", response_model=ModelPage)
def list_models(
    user: CurrentUser,
    db: Db,
    dataset_id: uuid.UUID | None = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 10,
) -> ModelPage:
    items, total = predictions.history(db, user.id, dataset_id, page, page_size)
    return ModelPage(
        items=[predictions.summary(r) for r in items], total=total, page=page, page_size=page_size
    )


@router.get("/models/{model_id}/evaluation", response_model=SavedModel)
def evaluation(model_id: uuid.UUID, user: CurrentUser, db: Db) -> SavedModel:
    record = predictions.find(db, user.id, model_id)
    if not record:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return predictions.detail(record)
