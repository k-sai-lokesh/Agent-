"""Test database fixtures.

Tests erase tables, so they only run against a database whose name ends in `_test`.
"""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, text
from sqlalchemy.engine import make_url

from app.core.config import get_settings
from app.database import session
from app.main import app
from app.security.rate_limit import (
    agent_limiter,
    analytics_limiter,
    ip_limiter,
    login_limiter,
    profile_limiter,
    register_limiter,
    report_limiter,
    training_limiter,
    upload_limiter,
)

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def no_gemini_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests never call Google, even when .env holds a real key."""
    monkeypatch.setattr(get_settings(), "gemini_api_key", SecretStr(""))
    monkeypatch.setattr(get_settings(), "llm_provider", "")


@pytest.fixture(scope="session")
def test_engine() -> Iterator[Engine]:
    raw_url = os.getenv("TEST_DATABASE_URL")
    if not raw_url:
        pytest.skip("TEST_DATABASE_URL is not set")
    url = make_url(raw_url)
    if not (url.database or "").endswith("_test"):
        pytest.exit("TEST_DATABASE_URL must name a database ending in '_test'", returncode=2)

    server = session.build_engine(
        url.set(database="postgres").render_as_string(hide_password=False)
    )
    with server.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        exists = connection.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}
        )
        if not exists:
            connection.execute(text(f'CREATE DATABASE "{url.database}"'))
    server.dispose()

    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", raw_url.replace("%", "%%"))
    command.upgrade(config, "head")

    engine = session.build_engine(raw_url)
    yield engine
    engine.dispose()


@pytest.fixture
def database(
    test_engine: Engine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Engine:
    """An empty, migrated database that the application is connected to."""
    with test_engine.begin() as connection:
        connection.execute(text("TRUNCATE users, user_sessions, audit_logs CASCADE"))
    monkeypatch.setattr(session, "get_engine", lambda: test_engine)
    # Uploads go to a throwaway folder, never the real storage.
    monkeypatch.setattr(get_settings(), "storage_path", tmp_path / "storage")
    for limiter in (
        login_limiter,
        ip_limiter,
        register_limiter,
        upload_limiter,
        profile_limiter,
        analytics_limiter,
        agent_limiter,
        training_limiter,
        report_limiter,
    ):
        limiter.reset()
    return test_engine


@pytest.fixture
def client(database: Engine) -> TestClient:
    return TestClient(app)
