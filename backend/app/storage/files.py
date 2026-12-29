"""Where uploaded files live on disk. Names are generated here, never taken from the user."""

import uuid
from pathlib import Path
from typing import BinaryIO

from app.core.config import get_settings

CHUNK = 1024 * 1024


class FileTooLarge(Exception):
    pass


def stored_path(user_id: uuid.UUID, dataset_id: uuid.UUID, file_type: str) -> Path:
    root = get_settings().storage_root
    path = (root / str(user_id) / f"{dataset_id}.{file_type}").resolve()
    # Defence in depth: a bad file_type must not be able to leave the storage folder.
    if not path.is_relative_to(root):
        raise ValueError("Path escapes the storage folder")
    return path


def save_temporary(source: BinaryIO, limit: int) -> tuple[Path, int]:
    """Copy an upload to a temporary file, refusing it as soon as it passes the limit."""
    folder = get_settings().storage_root / "tmp"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / uuid.uuid4().hex
    size = 0
    try:
        with path.open("wb") as target:
            while chunk := source.read(CHUNK):
                size += len(chunk)
                if size > limit:
                    raise FileTooLarge
                target.write(chunk)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return path, size


def move_into_place(temporary: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary.replace(destination)
