"""Ask a question; see which agents worked on it."""

import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse

from app.agents import planner
from app.agents.catalog import agents
from app.api.auth import client_ip, enforce
from app.llm import gemini
from app.schemas.agents import (
    AgentInfo,
    AgentStatus,
    Execution,
    ExecutionPage,
    ExecutionRequest,
    LlmInfo,
)
from app.security.dependencies import CurrentUser, Db
from app.security.rate_limit import agent_limiter
from app.services import dataset_loader, datasets, executions, live, monitor
from app.services.auth import audit

router = APIRouter(prefix="/api/agents", tags=["agents"])


@router.get("", response_model=list[AgentInfo])
def list_agents(_: CurrentUser) -> list[AgentInfo]:
    return agents()


@router.get("/status", response_model=list[AgentStatus])
def agent_status(user: CurrentUser, db: Db) -> list[AgentStatus]:
    """Every agent with what it has done for you."""
    return monitor.agent_status(db, user.id)


@router.get("/llm", response_model=LlmInfo)
def llm_info(_: CurrentUser) -> LlmInfo:
    """Whether Gemini is set up. The key itself is never sent to the browser."""
    client = gemini.configured()
    return LlmInfo(available=client is not None, model=client.model if client else None)


@router.get("/suggestions", response_model=list[str])
def suggestions(
    dataset_id: uuid.UUID, user: CurrentUser, db: Db, sheet: Annotated[int, Query(ge=0)] = 0
) -> list[str]:
    """Example questions that fit this dataset's columns."""
    dataset = datasets.find(db, user.id, dataset_id)
    if not dataset or sheet >= len(dataset.sheets):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dataset not found")
    record = dataset.sheets[sheet]
    columns = [planner.Column(c.name, c.kind, c.unique_count) for c in record.columns]
    return planner.suggestions(columns, record.row_count)


@router.post("/execute", response_model=Execution, status_code=status.HTTP_201_CREATED)
def execute(body: ExecutionRequest, user: CurrentUser, request: Request, db: Db) -> Execution:
    enforce(agent_limiter, str(user.id))
    user_id = user.id
    try:
        record = executions.execute(db, user_id, body)
    except dataset_loader.DatasetNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dataset not found")
    except dataset_loader.DatasetUnreadable as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error))
    audit(db, "agent_run", client_ip(request), user_id)
    db.commit()
    return executions.detail(record)


@router.post("/execute/stream", response_class=StreamingResponse)
def execute_live(
    body: ExecutionRequest, user: CurrentUser, request: Request, db: Db
) -> StreamingResponse:
    """The same run as /execute, reported as it happens (Server-Sent Events).

    Events: `working` (an agent started), `step` (what it did), then `done` with the saved
    run, or `error`.
    """
    enforce(agent_limiter, str(user.id))
    user_id = user.id
    # Refuse here, while a proper status code can still be sent.
    if not datasets.find(db, user_id, body.dataset_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dataset not found")
    db.close()  # the run opens its own connection
    return StreamingResponse(
        live.events(user_id, client_ip(request), body),
        media_type="text/event-stream",
        # X-Accel-Buffering stops Nginx from holding the events back until the end.
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/executions", response_model=ExecutionPage)
def list_executions(
    user: CurrentUser,
    db: Db,
    dataset_id: uuid.UUID | None = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 10,
) -> ExecutionPage:
    items, total = executions.history(db, user.id, dataset_id, page, page_size)
    return ExecutionPage(
        items=[executions.summary(r) for r in items], total=total, page=page, page_size=page_size
    )


@router.get("/executions/{execution_id}", response_model=Execution)
def get_execution(execution_id: uuid.UUID, user: CurrentUser, db: Db) -> Execution:
    record = executions.find(db, user.id, execution_id)
    if not record:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return executions.detail(record)
