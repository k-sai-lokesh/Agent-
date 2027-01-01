"""Machine learning libraries, loaded only when first needed.

A computer may refuse to load one (Windows Smart App Control, for example). That must not
stop the whole application, so nothing here is imported at start-up.
"""

import importlib
import logging
from types import ModuleType

from app.analytics.common import AnalysisError

logger = logging.getLogger("agentiq.ml")


def optional(name: str) -> ModuleType | None:
    """The module, or None when it is not installed or cannot be loaded."""
    try:
        return importlib.import_module(name)
    except ImportError as error:
        logger.info("%s is not available: %s", name, error)
        return None
    except OSError as error:  # a native library that is present but will not load
        logger.warning("%s could not be loaded: %s", name, error)
        return None


def require(name: str) -> ModuleType:
    module = optional(name)
    if module is None:
        package = {"sklearn": "scikit-learn"}.get(name.split(".")[0], name.split(".")[0])
        raise AnalysisError(f"This needs {package}, which could not be loaded on this computer.")
    return module
