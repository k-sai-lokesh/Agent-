"""A run reported while it happens, as Server-Sent Events."""

import json
import logging
import threading
import uuid
from collections.abc import Iterator
from queue import Empty, SimpleQueue

from sqlalchemy.orm import Session

from app.database import session
from app.schemas.agents import ExecutionRequest
from app.services import dataset_loader, executions
from app.services.auth import audit

logger = logging.getLogger("agentiq.live")

# A comment sent during a long silence, so that a proxy does not drop the connection.
KEEP_ALIVE_SECONDS = 15


def message(event: str, data: str) -> str:
    return f"event: {event}\ndata: {data}\n\n"


def events(user_id: uuid.UUID, ip: str, request: ExecutionRequest) -> Iterator[str]:
    """Run the question on its own thread and yield each event as it arrives.

    One thread owns the run and its database session from start to finish. If the browser
    goes away, the run still finishes and is saved to the history.
    """
    queue: SimpleQueue[str | None] = SimpleQueue()

    def send(event: str, data: dict) -> None:
        queue.put(message(event, json.dumps(data)))

    def work() -> None:
        try:
            with Session(session.get_engine(), expire_on_commit=False) as db:
                record = executions.execute(db, user_id, request, on_event=send)
                audit(db, "agent_run", ip, user_id)
                db.commit()
                queue.put(message("done", executions.detail(record).model_dump_json()))
        except dataset_loader.DatasetNotFound:
            send("error", {"detail": "Dataset not found"})
        except dataset_loader.DatasetUnreadable as error:
            send("error", {"detail": str(error)})
        except Exception:
            # Log the detail, but never send internal error text to the client.
            logger.exception("Live run failed")
            send("error", {"detail": "Internal server error"})
        finally:
            queue.put(None)

    threading.Thread(target=work, name="agent-run", daemon=True).start()
    while True:
        try:
            item = queue.get(timeout=KEEP_ALIVE_SECONDS)
        except Empty:
            yield ": still working\n\n"
            continue
        if item is None:
            return
        yield item
