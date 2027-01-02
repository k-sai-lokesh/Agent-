"""Saving, finding and deleting reports. Every query is filtered by the owner."""

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, defer

from app.agents import reporting
from app.core.config import get_settings
from app.models import AgentExecution, AnalysisRequest, Report
from app.schemas.agents import Step, TaskResult
from app.schemas.reports import ReportContent
from app.services import datasets, quality

FULL = "The report was not saved: you have reached the limit. Delete an old report first."


class NothingToReport(Exception):
    pass


class TooManyReports(Exception):
    pass


def has_room(db: Session, user_id: uuid.UUID) -> bool:
    count = db.scalar(select(func.count(Report.id)).where(Report.user_id == user_id)) or 0
    return count < get_settings().max_reports_per_user


def save(
    db: Session,
    user_id: uuid.UUID,
    content: ReportContent,
    dataset_id: uuid.UUID,
    sheet: int,
    request_id: uuid.UUID,
) -> Report | None:
    """None when the user is at the limit. The caller commits."""
    if not has_room(db, user_id):
        return None
    report = Report(
        id=uuid.uuid4(),
        user_id=user_id,
        dataset_id=dataset_id,
        request_id=request_id,
        sheet=sheet,
        title=content.title[:500],
        dataset_name=content.dataset_name,
        content=content.model_dump(mode="json"),
    )
    db.add(report)
    db.flush()
    db.refresh(report, ["created_at"])
    return report


def from_run(
    db: Session, user_id: uuid.UUID, run: AnalysisRequest, title: str | None
) -> Report:
    """Turn a saved answer into a report, without running the analysis again."""
    outcome = run.outcome
    results = [TaskResult.model_validate(r) for r in outcome["results"]]
    if not results:
        raise NothingToReport
    if not has_room(db, user_id):
        raise TooManyReports
    dataset = datasets.find(db, user_id, run.dataset_id)
    assert dataset is not None  # the run is the user's, and goes when its dataset does
    sheet = dataset.sheets[run.sheet]
    checked = quality.stored(dataset)
    score, issues = None, []
    if checked:
        part = checked.sheets[run.sheet]
        score = part.score
        issues = [
            f"{i.column}: {i.message}" if i.column else i.message
            for i in part.issues
            if i.severity in ("high", "medium")
        ][:5]

    trace: list[dict] = []
    chosen = reporting.draw(results, sheet.row_count, score, trace)
    earlier = [Step.model_validate(s, from_attributes=True).model_dump(mode="json")
               for s in run.steps]
    content = reporting.write(
        trace,
        earlier + trace,
        title=title or run.question,
        question=run.question,
        dataset_name=dataset.original_filename,
        sheet_name=sheet.name,
        rows=sheet.row_count,
        columns=sheet.column_count,
        quality={"score": score, "issues": issues},
        planned_by=run.mode,
        results=results,
        chosen=chosen,
        summary=outcome["answer"],
        narrative=outcome.get("narrative"),
        plan=outcome["plan"],
        warnings=outcome["warnings"],
    )
    # The two agents really did this work, so it is recorded like any other step.
    run.steps += [
        AgentExecution(position=len(earlier) + i, **Step.model_validate(s).model_dump())
        for i, s in enumerate(trace)
    ]
    report = save(
        db, user_id, ReportContent.model_validate(content), run.dataset_id, run.sheet, run.id
    )
    assert report is not None  # room was checked above
    run.outcome = outcome | {"report_id": str(report.id)}
    return report


def find(db: Session, user_id: uuid.UUID, report_id: uuid.UUID) -> Report | None:
    return db.scalar(select(Report).where(Report.id == report_id, Report.user_id == user_id))


def search(
    db: Session,
    user_id: uuid.UUID,
    text: str,
    dataset_id: uuid.UUID | None,
    page: int,
    page_size: int,
) -> tuple[list[Report], int]:
    where = [Report.user_id == user_id]
    if text:
        # autoescape: % and _ typed by the user are ordinary characters.
        where.append(
            or_(
                Report.title.icontains(text, autoescape=True),
                Report.dataset_name.icontains(text, autoescape=True),
            )
        )
    if dataset_id:
        where.append(Report.dataset_id == dataset_id)
    total = db.scalar(select(func.count(Report.id)).where(*where)) or 0
    items = db.scalars(
        select(Report)
        .where(*where)
        .options(defer(Report.content))  # the list does not need it
        .order_by(Report.created_at.desc(), Report.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return list(items), total
