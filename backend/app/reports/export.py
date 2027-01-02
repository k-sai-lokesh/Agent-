"""One place to turn a report into a file of the asked-for kind."""

import logging
from datetime import datetime

from app.schemas.reports import Format, ReportContent

logger = logging.getLogger("agentiq.reports")

TYPES = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv; charset=utf-8",
    "json": "application/json",
}


class Unavailable(Exception):
    pass


def render(content: ReportContent, format: Format, made: datetime) -> tuple[bytes, str]:
    # Imported when first used, so a library the computer blocks cannot stop the app starting.
    try:
        if format == "pdf":
            from app.reports import pdf

            body = pdf.render(content, made)
        elif format == "xlsx":
            from app.reports import excel

            body = excel.render(content, made)
        elif format == "csv":
            from app.reports import plain

            body = plain.as_csv(content)
        else:
            body = content.model_dump_json(indent=2).encode()
    except ImportError as error:
        logger.exception("A report library could not be loaded")
        raise Unavailable(
            f"{format.upper()} files cannot be made on this computer. Try another format."
        ) from error
    return body, TYPES[format]
