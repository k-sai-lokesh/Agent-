"""Questions, plans, agent steps and answers."""

import uuid
from datetime import datetime, timezone
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, Field, field_validator

from app.schemas.analytics import ToolResult

AgentName = Literal[
    "supervisor",
    "data_engineer",
    "data_quality",
    "descriptive",
    "diagnostic",
    "predictive",
    "prescriptive",
    "visualization",
    "report",
    "research",
]
# Who read the question.
Mode = Literal["rules", "gemini"]
# The database hands times back in its own zone; the API always speaks UTC.
UtcDatetime = Annotated[datetime, AfterValidator(lambda t: t.astimezone(timezone.utc))]
StepStatus = Literal["completed", "failed", "skipped"]
RunStatus = Literal["completed", "partial", "failed", "unclear", "not_available"]


def tidy_text(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    # Control characters (including NUL, which the database refuses) become spaces.
    return " ".join("".join(c if c.isprintable() else " " for c in value).split())


class LlmInfo(BaseModel):
    available: bool
    model: str | None = None


class AgentInfo(BaseModel):
    name: AgentName
    title: str
    description: str
    available: bool
    phase: int  # the build phase that adds it


class Task(BaseModel):
    agent: AgentName
    tool: str
    title: str
    params: dict[str, Any]
    reason: str
    focus: str | None = None  # the column the question is about


class Unavailable(BaseModel):
    agent: AgentName
    message: str


class Plan(BaseModel):
    tasks: list[Task] = []
    assumptions: list[str] = []  # choices made that the question did not spell out
    notes: list[str] = []  # things that could not be done with this data
    # Only filled in runs saved before every agent existed. Kept so they still open.
    unavailable: list[Unavailable] = []
    report: bool = False  # the question asked for one


class Step(BaseModel):
    agent: AgentName
    task: str
    status: StepStatus
    started_at: UtcDatetime
    duration_ms: float
    attempts: int = 1
    summary: str = ""
    error: str | None = None


class RecentStep(Step):
    request_id: uuid.UUID
    dataset_id: uuid.UUID
    sheet: int
    question: str


class AgentStatus(AgentInfo):
    """What an agent has actually done for this user."""

    completed: int = 0
    failed: int = 0
    skipped: int = 0
    average_ms: float | None = None  # of the steps it ran
    last_run_at: UtcDatetime | None = None
    recent: list[RecentStep] = []


class TaskResult(BaseModel):
    agent: AgentName
    task: str
    result: ToolResult


class ExecutionRequest(BaseModel):
    dataset_id: uuid.UUID
    sheet: int = Field(0, ge=0)
    question: str = Field(min_length=3, max_length=500)
    use_gemini: bool = False  # sending anything to Google is opted into per question

    @field_validator("question", mode="before")
    @classmethod
    def tidy(cls, value: Any) -> Any:
        return tidy_text(value)


class ExecutionSummary(BaseModel):
    id: uuid.UUID
    dataset_id: uuid.UUID
    sheet: int
    question: str
    status: RunStatus
    created_at: UtcDatetime
    duration_ms: float


class Execution(ExecutionSummary):
    mode: Mode
    answer: list[str]
    narrative: str | None = None  # Gemini's summary, shown beside the computed answer
    plan: Plan
    steps: list[Step]
    results: list[TaskResult]
    warnings: list[str]
    suggestions: list[str]
    report_id: uuid.UUID | None = None


class ExecutionPage(BaseModel):
    items: list[ExecutionSummary]
    total: int
    page: int
    page_size: int
