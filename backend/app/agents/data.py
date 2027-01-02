"""The data engineer and data quality agents."""

import logging
import uuid

import pandas as pd
from langgraph.runtime import Runtime
from sqlalchemy.exc import OperationalError

from app.agents.base import Context, step
from app.analytics.common import Data
from app.services import dataset_loader, quality
from app.workflows.state import AgentState

MAX_ISSUES = 5
logger = logging.getLogger("agentiq.agents")


def _quarters(values: pd.Series) -> int:
    dates = values.dropna()
    if dates.dt.tz is not None:
        dates = dates.dt.tz_convert("UTC").dt.tz_localize(None)
    return int(dates.dt.to_period("Q").nunique())


def data_engineer(state: AgentState, runtime: Runtime[Context]) -> dict:
    """Load the sheet through the approved loader and describe it. Nothing is changed."""
    context = runtime.context
    trace: list[dict] = []
    attempt = runtime.execution_info.node_attempt if runtime.execution_info else 1
    with step(trace, "data_engineer", "Load and inspect the dataset", attempt) as record:
        try:
            loaded = dataset_loader.load(
                context.db, uuid.UUID(state["dataset_id"]), context.user_id, state["sheet"]
            )
        except OperationalError:
            context.db.rollback()  # so that the retry starts clean
            raise
        context.data = Data(loaded.frame, {c.name: c.kind for c in loaded.sheet.columns})
        schema = [
            {"name": c.name, "kind": c.kind, "unique": c.unique_count, "missing": c.missing_count}
            for c in loaded.sheet.columns
        ]
        for column in schema:
            if column["kind"] == "date":
                column["quarters"] = _quarters(loaded.frame[column["name"]])
        rows, columns = loaded.sheet.row_count, loaded.sheet.column_count
        names = loaded.dataset.original_filename, loaded.sheet.name
        record.summary = f"Loaded {rows:,} rows and {columns} columns. The stored file is unchanged."
    return {
        "dataset_schema": schema,
        "row_count": rows,
        "column_count": columns,
        "dataset_name": names[0],
        "sheet_name": names[1],
        "warnings": list(loaded.sheet.warnings),
        "execution_trace": trace,
    }


def data_quality(state: AgentState, runtime: Runtime[Context]) -> dict:
    """Report the saved quality check, running it first if the dataset has none."""
    context = runtime.context
    dataset_id = uuid.UUID(state["dataset_id"])
    trace: list[dict] = []
    results: dict = {}
    with step(trace, "data_quality", "Check data quality") as record:
        try:
            loaded = dataset_loader.load(context.db, dataset_id, context.user_id, state["sheet"])
            report = quality.stored(loaded.dataset) or quality.run(
                context.db, dataset_id, context.user_id
            )
            sheet = report.sheets[state["sheet"]]
        except Exception:
            # The question can still be answered without the quality check.
            context.db.rollback()
            logger.exception("Quality check failed")
            record.fail("The quality check could not be run.")
        else:
            serious = [i for i in sheet.issues if i.severity in ("high", "medium")]
            issues = [
                f"{i.column}: {i.message}" if i.column else i.message
                for i in serious[:MAX_ISSUES]
            ]
            record.summary = (
                f"Quality score {sheet.score:g} out of 100. "
                f"{len(sheet.issues)} finding(s), {len(serious)} of them high or medium."
            )
            results = {"score": sheet.score, "issues": issues}
    return {"data_quality_results": results, "execution_trace": trace}
