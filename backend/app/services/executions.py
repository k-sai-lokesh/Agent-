"""Run a question through the agent graph, save it and read it back."""

import time
import uuid
from collections.abc import Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.base import Context
from app.llm import gemini
from app.models import AgentExecution, AnalysisRequest
from app.services import reports
from app.schemas.agents import (
    Execution,
    ExecutionRequest,
    ExecutionSummary,
    Step,
    TaskResult,
)
from app.schemas.reports import ReportContent
from app.workflows import graph


def execute(
    db: Session,
    user_id: uuid.UUID,
    request: ExecutionRequest,
    on_event: Callable[[str, dict], None] | None = None,
) -> AnalysisRequest:
    """The caller commits. Ownership is checked by the graph's first agent."""
    started = time.perf_counter()
    llm = gemini.configured() if request.use_gemini else None
    warnings = []
    if request.use_gemini and not llm:
        warnings.append("Gemini is not set up on this server, so the built-in rules were used.")
    state = graph.run(
        Context(db, user_id, llm=llm), request.dataset_id, request.sheet, request.question,
        warnings, on_event,
    )
    record = AnalysisRequest(
        id=uuid.UUID(state["execution_id"]),
        user_id=user_id,
        dataset_id=request.dataset_id,
        sheet=request.sheet,
        question=request.question,
        mode=state["execution_mode"],
        status=state["workflow_status"],
        duration_ms=round((time.perf_counter() - started) * 1000, 1),
        outcome={
            "answer": state["answer"],
            "narrative": state["narrative"],
            "plan": state["analytical_plan"],
            "results": [
                TaskResult.model_validate(r).model_dump(mode="json") for r in state["results"]
            ],
            "warnings": state["warnings"],
            "suggestions": state["suggestions"],
        },
    )
    record.steps = [
        AgentExecution(position=i, **Step.model_validate(s).model_dump())
        for i, s in enumerate(state["execution_trace"])
    ]
    db.add(record)
    db.flush()
    _keep_report(db, record, state)
    db.refresh(record, ["created_at"])
    return record


def _keep_report(db: Session, record: AnalysisRequest, state: dict) -> None:
    content = state.get("report_content")
    warnings = list(record.outcome["warnings"])
    saved = None
    if content:
        saved = reports.save(
            db, record.user_id, ReportContent.model_validate(content),
            record.dataset_id, record.sheet, record.id,
        )
        if not saved:
            warnings.append(reports.FULL)
    elif state["analytical_plan"]["report"]:
        warnings.append("No report was made, because no analysis produced a result.")
    record.outcome = record.outcome | {
        "warnings": warnings, "report_id": str(saved.id) if saved else None
    }


def summary(record: AnalysisRequest) -> ExecutionSummary:
    return ExecutionSummary.model_validate(record, from_attributes=True)


def detail(record: AnalysisRequest) -> Execution:
    return Execution(
        **summary(record).model_dump(),
        mode=record.mode,
        steps=[Step.model_validate(s, from_attributes=True) for s in record.steps],
        **record.outcome,
    )


def find(db: Session, user_id: uuid.UUID, execution_id: uuid.UUID) -> AnalysisRequest | None:
    return db.scalar(
        select(AnalysisRequest).where(
            AnalysisRequest.id == execution_id, AnalysisRequest.user_id == user_id
        )
    )


def history(
    db: Session, user_id: uuid.UUID, dataset_id: uuid.UUID | None, page: int, page_size: int
) -> tuple[list[AnalysisRequest], int]:
    """Newest first. Only ever this user's own questions."""
    where = [AnalysisRequest.user_id == user_id]
    if dataset_id:
        where.append(AnalysisRequest.dataset_id == dataset_id)
    total = db.scalar(select(func.count()).select_from(AnalysisRequest).where(*where)) or 0
    items = db.scalars(
        select(AnalysisRequest)
        .where(*where)
        .order_by(AnalysisRequest.created_at.desc(), AnalysisRequest.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return list(items), total
