"""The one approved way to read a dataset's contents.

Agents and analytics tools call `load`; they are never given a file path.
"""

import threading
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from sqlalchemy.orm import Session

from app.data_processing.errors import ParseError
from app.data_processing.parse import parse_file
from app.models import Dataset, DatasetSheet
from app.services import datasets
from app.storage import files


class DatasetNotFound(Exception):
    """No such dataset for this user (including datasets that belong to someone else)."""


class DatasetUnreadable(Exception):
    pass


@dataclass
class LoadedDataset:
    dataset: Dataset
    sheet: DatasetSheet
    frame: pd.DataFrame


# Reading a large file takes seconds, and a stored file never changes, so the last few
# parsed datasets are kept in memory.
_CACHE_SIZE = 3
_cache: OrderedDict[uuid.UUID, list[pd.DataFrame]] = OrderedDict()
_lock = threading.Lock()


def _frames(path: Path, dataset: Dataset) -> list[pd.DataFrame]:
    with _lock:
        if dataset.id in _cache:
            _cache.move_to_end(dataset.id)
            return _cache[dataset.id]
    frames = [sheet.frame for sheet in parse_file(path, dataset.file_type, dataset.header_mode)]
    with _lock:
        _cache[dataset.id] = frames
        while len(_cache) > _CACHE_SIZE:
            _cache.popitem(last=False)
    return frames


def forget(dataset_id: uuid.UUID) -> None:
    with _lock:
        _cache.pop(dataset_id, None)


def load(db: Session, dataset_id: uuid.UUID, user_id: uuid.UUID, sheet: int = 0) -> LoadedDataset:
    dataset = datasets.find(db, user_id, dataset_id)
    if not dataset or not 0 <= sheet < len(dataset.sheets):
        raise DatasetNotFound
    record = dataset.sheets[sheet]
    path = files.stored_path(dataset.user_id, dataset.id, dataset.file_type)
    if not path.is_file():
        raise DatasetUnreadable("The stored file is missing. Delete the dataset and upload it again.")
    try:
        # A copy, so whoever uses it cannot change what the next caller sees.
        frame = _frames(path, dataset)[sheet].copy(deep=False)
    except (ParseError, IndexError) as error:
        raise DatasetUnreadable("The stored file can no longer be read.") from error
    if frame.shape != (record.row_count, record.column_count):
        raise DatasetUnreadable(
            "The stored file no longer matches its description. Upload it again."
        )
    return LoadedDataset(dataset, record, frame)
