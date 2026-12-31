"""List every compiled Python file that this computer refuses to load.

Run it with the backend's Python, from the `backend` folder:

    .\\.venv\\Scripts\\python.exe ..\\scripts\\check_blocked.py

It only tries to import what is already installed. It changes nothing.
"""

import importlib
import sys
import sysconfig
import warnings
from importlib.machinery import EXTENSION_SUFFIXES
from pathlib import Path


def compiled_modules(folder: Path) -> list[str]:
    names = set()
    for suffix in sorted(EXTENSION_SUFFIXES, key=len, reverse=True):
        for path in folder.rglob(f"*{suffix}"):
            parts = path.relative_to(folder).as_posix()[: -len(suffix)].split("/")
            if all(part.isidentifier() for part in parts):
                names.add(".".join(parts))
    return sorted(names)


def main() -> int:
    warnings.simplefilter("ignore")
    folder = Path(sysconfig.get_paths()["platlib"])
    names = compiled_modules(folder)
    blocked: dict[str, str] = {}
    # psycopg_binary refuses to be imported on its own, so psycopg goes first.
    for name in ["psycopg", *names]:
        try:
            importlib.import_module(name)
        except BaseException as error:  # a test module may raise anything at all
            text = str(error)
            if "DLL load failed" in text or "Application Control" in text:
                blocked.setdefault(name.split(".")[0], f"{name}: {text}")
    print(f"Checked {len(names)} compiled files in {folder}")
    if not blocked:
        print("Nothing is blocked.")
        return 0
    print(f"Blocked packages: {', '.join(sorted(blocked))}")
    for line in blocked.values():
        print(f"  {line}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
