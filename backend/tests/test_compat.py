"""The app must start when Windows refuses to load `meteorjson`."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from app import compat

BACKEND = Path(__file__).resolve().parents[1]

# A fresh process, so nothing is already imported.
START_WITH_IT_BLOCKED = """
import sys

class Block:
    def find_spec(self, name, path=None, target=None):
        if name == "meteorjson" or name.startswith("meteorjson."):
            raise ImportError("DLL load failed: blocked by an Application Control policy")

sys.meta_path.insert(0, Block())
import app.main
import meteorjson
assert meteorjson.dumps is sys.modules["app.compat"].dumps
print("started", len(app.main.app.routes) > 0)
"""


def test_app_starts_when_the_library_is_blocked() -> None:
    result = subprocess.run(
        [sys.executable, "-c", START_WITH_IT_BLOCKED],
        cwd=BACKEND, capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert "started True" in result.stdout
    assert "using Python's json instead" in result.stderr


def test_stand_in_reads_and_writes_json() -> None:
    value = {"city": "Hyderabad ₹", "sales": [1, 2.5, None, True]}
    text = compat.dumps(value)
    assert isinstance(text, bytes) and compat.loads(text) == value
    assert compat.loads(memoryview(text)) == value
    assert compat.dumps({"a": compat.Fragment(b"[1]")}) == b'{"a":[1]}'
    assert compat.dumps({1}, default=list) == b"[1]"
    with pytest.raises(TypeError):
        compat.dumps(object())
    with pytest.raises(json.JSONDecodeError):
        compat.loads("{")


# The whole route a sign-in takes, using the other driver.
SIGN_UP_WITHOUT_PSYCOPG = """
import os, sys, uuid

class Block:
    def find_spec(self, name, path=None, target=None):
        if name == "psycopg_binary._psycopg":
            raise ImportError("DLL load failed: blocked by an Application Control policy")

sys.meta_path.insert(0, Block())
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]

from fastapi.testclient import TestClient
from app.database.session import get_engine
from app.main import app

assert get_engine().dialect.driver == "pg8000"
client = TestClient(app)
email = f"{uuid.uuid4().hex}@example.com"
body = {"email": email, "password": "correct-horse-battery", "full_name": "Ravi \\u20b9"}
assert client.post("/api/auth/register", json=body).status_code == 201
assert client.post("/api/auth/register", json=body).status_code == 409
assert client.get("/api/auth/me").json()["full_name"] == "Ravi \\u20b9"
print("signed up")
"""


def test_sign_up_works_when_the_database_driver_is_blocked(database) -> None:
    result = subprocess.run(
        [sys.executable, "-c", SIGN_UP_WITHOUT_PSYCOPG],
        cwd=BACKEND, capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert "signed up" in result.stdout
    assert "using pg8000 instead" in result.stdout + result.stderr
