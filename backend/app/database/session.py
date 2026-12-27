"""SQLAlchemy engine and connectivity check."""

import logging
from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings

logger = logging.getLogger("agentiq.database")


def build_engine(url: str, connect_timeout: int = 3) -> Engine:
    return create_engine(
        url,
        pool_pre_ping=True,
        # client_encoding: a server created with SQL_ASCII encoding otherwise returns
        # bytes instead of text, and SQLAlchemy fails while connecting.
        connect_args={"connect_timeout": connect_timeout, "client_encoding": "utf8"},
    )


@lru_cache
def get_engine() -> Engine:
    return build_engine(get_settings().database_url)


def get_db() -> Iterator[Session]:
    """One database session per request. Endpoints commit explicitly."""
    with Session(get_engine(), expire_on_commit=False) as db:
        yield db


def database_is_reachable() -> bool:
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logger.exception("Database connectivity check failed")
        return False
    return True
