"""Making, reading, downloading and deleting reports."""

import re
import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, Response, status

from app.api.auth import client_ip, enforce
from app.models import Report
from app.reports import export
from app.schemas.agents import ExecutionRequest
from app.schemas.reports import (
    Format,
    ReportContent,
    ReportDetail,
    ReportPage,
    ReportRequest,
    ReportSummary,
)
from app.security.dependencies import CurrentUser, Db
from app.security.rate_limit import report_limiter
from app.services import dataset_loader, executions, reports
from app.services.auth import audit

router = APIRouter(prefix="/api/reports", tags=["reports"])

FULL_REPORT_QUESTION = "Generate a complete report"


def _summary(report: Report) -> ReportSummary:
    return ReportSummary.model_validate(report, from_attributes=True)


def _find(db: Db, user_id: uuid.UUID, report_id: uuid.UUID) -> Report:
    report = reports.find(db, user_id, report_id)
    if not report:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report not found")
    return report


@router.post("/generate", response_model=ReportSummary, status_code=status.HTTP_201_CREATED)
def generate(
    body: ReportRequest, user: CurrentUser, request: Request, db: Db
) -> ReportSummary:
    if (body.run_id is None) == (body.dataset_id is None):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Give either a saved answer or a dataset."
        )
    enforce(report_limiter, str(user.id))
    user_id = user.id
    if not reports.has_room(db, user_id):
        raise HTTPException(status.HTTP_409_CONFLICT, reports.FULL)

    if body.run_id:
        run = executions.find(db, user_id, body.run_id)
        if not run:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
        try:
            report = reports.from_run(db, user_id, run, body.title)
        except reports.NothingToReport:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "This answer has no results to put in a report."
            )
    else:
        # A whole dataset: the agents do a full run, which also appears in the history.
        try:
            run = executions.execute(
                db,
                user_id,
                ExecutionRequest(
                    dataset_id=body.dataset_id, sheet=body.sheet, question=FULL_REPORT_QUESTION
                ),
            )
        except dataset_loader.DatasetNotFound:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Dataset not found")
        except dataset_loader.DatasetUnreadable as error:
            raise HTTPException(status.HTTP_409_CONFLICT, str(error))
        report_id = run.outcome["report_id"]
        if not report_id:
            db.commit()  # keep the run, so its steps show what went wrong
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "No analysis could be run on this data, so there is nothing to report.",
            )
        report = _find(db, user_id, uuid.UUID(report_id))
        if body.title:
            report.title = body.title
            report.content = report.content | {"title": body.title}
    audit(db, "report_made", client_ip(request), user_id)
    db.commit()
    return _summary(report)


@router.get("", response_model=ReportPage)
def list_reports(
    user: CurrentUser,
    db: Db,
    search: Annotated[str, Query(max_length=100)] = "",
    dataset_id: uuid.UUID | None = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 10,
) -> ReportPage:
    text = search.replace("\x00", "").strip()
    items, total = reports.search(db, user.id, text, dataset_id, page, page_size)
    return ReportPage(
        items=[_summary(r) for r in items], total=total, page=page, page_size=page_size
    )


@router.get("/{report_id}", response_model=ReportDetail)
def get_report(report_id: uuid.UUID, user: CurrentUser, db: Db) -> ReportDetail:
    report = _find(db, user.id, report_id)
    return ReportDetail(
        **_summary(report).model_dump(),
        content=ReportContent.model_validate(report.content),
    )


@router.get("/{report_id}/download")
def download(
    report_id: uuid.UUID,
    user: CurrentUser,
    request: Request,
    db: Db,
    format: Format = "pdf",
) -> Response:
    enforce(report_limiter, str(user.id))
    report = _find(db, user.id, report_id)
    content = ReportContent.model_validate(report.content)
    try:
        body, media_type = export.render(content, format, report.created_at)
    except export.Unavailable as error:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(error))
    audit(db, f"report_download_{format}", client_ip(request), user.id)
    db.commit()
    # Only plain characters: a file name must not be able to add to the header.
    stem = re.sub(r"[^A-Za-z0-9]+", "-", content.dataset_name.rsplit(".", 1)[0]).strip("-")
    name = f"agentiq-{stem[:40] or 'report'}-{report.created_at:%Y-%m-%d}.{format}"
    return Response(
        body,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.delete("/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_report(report_id: uuid.UUID, user: CurrentUser, request: Request, db: Db) -> None:
    report = _find(db, user.id, report_id)
    # The answer it came from must stop offering to open it.
    run = report.request_id and executions.find(db, user.id, report.request_id)
    if run and run.outcome.get("report_id") == str(report.id):
        run.outcome = run.outcome | {"report_id": None}
    db.delete(report)
    audit(db, "report_deleted", client_ip(request), user.id)
    db.commit()
