"""What each agent has done for one user, read from the saved steps."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.catalog import agents
from app.models import AgentExecution, AnalysisRequest
from app.schemas.agents import AgentStatus, RecentStep, Step

RECENT_STEPS = 3


def agent_status(db: Session, user_id: uuid.UUID) -> list[AgentStatus]:
    mine = AnalysisRequest.user_id == user_id
    totals = db.execute(
        select(
            AgentExecution.agent,
            AgentExecution.status,
            func.count(),
            func.sum(AgentExecution.duration_ms),
            func.max(AgentExecution.started_at),
        )
        .join(AnalysisRequest)
        .where(mine)
        .group_by(AgentExecution.agent, AgentExecution.status)
    ).all()

    newest_first = (
        select(
            AgentExecution.id,
            func.row_number()
            .over(
                partition_by=AgentExecution.agent,
                order_by=(AgentExecution.started_at.desc(), AgentExecution.id.desc()),
            )
            .label("place"),
        )
        .join(AnalysisRequest)
        .where(mine)
        .subquery()
    )
    recent = db.execute(
        select(AgentExecution, AnalysisRequest)
        .join(AnalysisRequest)
        .join(newest_first, newest_first.c.id == AgentExecution.id)
        .where(newest_first.c.place <= RECENT_STEPS)
        .order_by(AgentExecution.started_at.desc(), AgentExecution.id.desc())
    ).all()

    result = []
    for info in agents():
        rows = [row for row in totals if row[0] == info.name]
        counts = {status: count for _, status, count, _, _ in rows}
        ran = [(count, total) for _, status, count, total, _ in rows if status != "skipped"]
        runs = sum(count for count, _ in ran)
        result.append(
            AgentStatus(
                **info.model_dump(),
                **counts,
                average_ms=round(sum(total for _, total in ran) / runs, 1) if runs else None,
                last_run_at=max((row[4] for row in rows), default=None),
                recent=[
                    RecentStep(
                        **Step.model_validate(step, from_attributes=True).model_dump(),
                        request_id=request.id,
                        dataset_id=request.dataset_id,
                        sheet=request.sheet,
                        question=request.question,
                    )
                    for step, request in recent
                    if step.agent == info.name
                ],
            )
        )
    return result
