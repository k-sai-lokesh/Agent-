"""Train or forecast, keep a record of the result, and read it back."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics import registry
from app.analytics.common import Data
from app.ml import forecast, supervised
from app.ml.tools import ForecastParams, PredictParams
from app.models import MlModel, ModelEvaluation
from app.schemas.predictions import Evaluation, ModelSummary, SavedModel


def _scores(data: Data, params: PredictParams | ForecastParams) -> tuple[str, str, list[Evaluation]]:
    """(target, chosen algorithm, how every candidate did). Uses the run just made."""
    if isinstance(params, PredictParams):
        trained = supervised.train(data, params.target, params.features or None, params.algorithm)
        return params.target, trained.chosen.name, [
            Evaluation(algorithm=s.name, is_selected=s.key == trained.chosen.key,
                       cv_score=s.cv, metrics=s.test)
            for s in trained.scores
        ]
    result = forecast.run(
        data, params.date, params.measure, params.aggregate, params.period, params.horizon
    )
    return result.measure, result.chosen.name, [
        # Forecasting methods are both chosen and scored on the same rolling tests.
        Evaluation(algorithm=s.name, is_selected=s.name == result.chosen.name, cv_score=s.mae,
                   metrics={"mae": s.mae, "rmse": s.rmse, "mape": s.mape})
        for s in result.scores
    ]


def create(
    db: Session, user_id: uuid.UUID, dataset_id: uuid.UUID, sheet: int, data: Data,
    params: PredictParams | ForecastParams,
) -> MlModel:
    """Raises AnalysisError when the data cannot support it. The caller commits."""
    kind = "predict" if isinstance(params, PredictParams) else "forecast"
    result = registry.run(kind, data, params.model_dump(exclude_none=True))
    target, algorithm, evaluations = _scores(data, params)
    record = MlModel(
        user_id=user_id, dataset_id=dataset_id, sheet=sheet, kind=kind, target=target[:300],
        algorithm=algorithm, params=params.model_dump(mode="json"),
        result=result.model_dump(mode="json"), rows_used=result.rows_used,
    )
    record.evaluations = [ModelEvaluation(**e.model_dump()) for e in evaluations]
    db.add(record)
    db.flush()
    db.refresh(record, ["created_at"])
    return record


def summary(record: MlModel) -> ModelSummary:
    return ModelSummary.model_validate(record, from_attributes=True)


def detail(record: MlModel) -> SavedModel:
    return SavedModel(
        **summary(record).model_dump(),
        params=record.params,
        result=record.result,
        evaluations=[Evaluation.model_validate(e, from_attributes=True) for e in record.evaluations],
    )


def find(db: Session, user_id: uuid.UUID, model_id: uuid.UUID) -> MlModel | None:
    return db.scalar(select(MlModel).where(MlModel.id == model_id, MlModel.user_id == user_id))


def history(
    db: Session, user_id: uuid.UUID, dataset_id: uuid.UUID | None, page: int, page_size: int
) -> tuple[list[MlModel], int]:
    """Newest first. Only ever this user's own models."""
    where = [MlModel.user_id == user_id]
    if dataset_id:
        where.append(MlModel.dataset_id == dataset_id)
    total = db.scalar(select(func.count()).select_from(MlModel).where(*where)) or 0
    items = db.scalars(
        select(MlModel)
        .where(*where)
        .order_by(MlModel.created_at.desc(), MlModel.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return list(items), total
