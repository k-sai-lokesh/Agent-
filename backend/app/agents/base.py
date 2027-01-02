"""What every agent shares: the run's context and how a step is recorded."""

import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.analytics.common import Data
from app.llm.gemini import Gemini
from app.schemas.agents import AgentName, Step


@dataclass
class Context:
    """Live objects for one run. They are passed beside the graph state, never stored in it."""

    db: Session
    user_id: uuid.UUID
    data: Data | None = None  # set by the data engineer; the analysts only read it
    llm: Gemini | None = None  # only when the question asked for it


class StepRecord:
    """Filled in by the agent while it works."""

    summary: str = ""
    error: str | None = None
    status: str = "completed"

    def fail(self, message: str) -> None:
        self.status = "failed"
        self.error = message

    def skip(self, message: str) -> None:
        self.status = "skipped"
        self.summary = message


@contextmanager
def step(steps: list[dict], agent: AgentName, task: str, attempts: int = 1) -> Iterator[StepRecord]:
    """Time a piece of work and add it to `steps` as plain, serializable data."""
    record = StepRecord()
    started_at = datetime.now(timezone.utc)
    started = time.perf_counter()
    yield record
    steps.append(
        Step(
            agent=agent,
            task=task,
            status=record.status,
            started_at=started_at,
            duration_ms=round((time.perf_counter() - started) * 1000, 1),
            attempts=attempts,
            summary=record.summary.replace("\x00", ""),
            error=record.error,
        ).model_dump(mode="json")
    )
