"""Pure-Python fallbacks for computers that refuse to load some compiled files.

Windows Smart App Control can block new, unsigned extension files. The blocked file stays
blocked; AgentIQ simply does without it:

* `meteorjson`, which `langgraph_sdk` imports at start-up. AgentIQ never uses the SDK's
  client, so Python's own `json` module is enough.
* `psycopg`, the PostgreSQL driver. `pg8000` does the same job and is written in Python.
"""

import importlib
import json
import logging
import sys
from collections.abc import Callable
from functools import lru_cache
from types import ModuleType
from typing import Any

logger = logging.getLogger("agentiq.compat")


class Fragment:
    """JSON text that `dumps` should include as it is."""

    def __init__(self, contents: bytes | str) -> None:
        self.contents = contents


def loads(data: bytes | bytearray | memoryview | str) -> Any:
    return json.loads(bytes(data) if isinstance(data, memoryview) else data)


def dumps(obj: Any, default: Callable[[Any], Any] | None = None, option: int | None = None) -> bytes:
    """The options are accepted and ignored; `default` handles types `json` does not know."""

    def convert(value: Any) -> Any:
        if isinstance(value, Fragment):
            return loads(value.contents)
        if default is not None:
            return default(value)
        raise TypeError(f"Type is not JSON serializable: {type(value).__name__}")

    text = json.dumps(obj, default=convert, ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False)
    return text.encode("utf-8")


def _stand_in() -> ModuleType:
    module = ModuleType("meteorjson")
    names = ["OPT_NON_STR_KEYS", "OPT_PASSTHROUGH_SUBCLASS", "OPT_SERIALIZE_DATACLASS",
             "OPT_SERIALIZE_NUMPY", "OPT_SERIALIZE_UUID"]
    for bit, name in enumerate(names):
        setattr(module, name, 1 << bit)
    module.Fragment = Fragment
    module.JSONDecodeError = json.JSONDecodeError
    module.dumps = dumps
    module.loads = loads
    return module


def ensure_json_library() -> bool:
    """Use the real library when it loads. Returns False if the stand-in was needed."""
    try:
        importlib.import_module("meteorjson")
        return True
    except ImportError as error:
        logger.warning("meteorjson could not be loaded (%s); using Python's json instead", error)
        sys.modules["meteorjson"] = _stand_in()
        return False


@lru_cache
def psycopg_loads() -> bool:
    try:
        importlib.import_module("psycopg")
        return True
    except ImportError as error:
        logger.warning("psycopg could not be loaded (%s); using pg8000 instead", error)
        return False


def ensure_pillow() -> None:
    """Let reportlab load when Windows blocks Pillow's compiled files.

    reportlab imports Pillow as it starts, but AgentIQ's reports contain no pictures, only
    text, tables and charts drawn as lines and boxes. So an empty stand-in is enough.
    """
    try:
        from PIL import Image  # noqa: F401
    except ImportError as error:
        for name in [m for m in sys.modules if m == "PIL" or m.startswith("PIL.")]:
            del sys.modules[name]
        package = ModuleType("PIL")
        package.Image = ModuleType("PIL.Image")
        sys.modules["PIL"] = package
        sys.modules["PIL.Image"] = package.Image
        logger.warning("Pillow could not be loaded (%s); reports need no pictures", error)
