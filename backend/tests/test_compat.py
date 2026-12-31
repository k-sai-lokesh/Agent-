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
