from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterator
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from irs990.parse.build import Rows, build_rows
from irs990.parse.readers import READERS
from irs990.parse.record import Record

OBJECT_ID = re.compile(r"(\d{18})_public\.xml")


@dataclass
class FileResult:
    file_name: str
    object_id: str | None
    rows: Rows | None
    error: str | None

    @property
    def loaded(self) -> bool:
        return self.error is None


def parse_file(path: Path, reader: Callable[[Path], Record]) -> FileResult:
    found = OBJECT_ID.fullmatch(path.name)
    if found is None:
        return FileResult(path.name, None, None, "file name has no 18-digit object_id")
    object_id = found.group(1)
    try:
        return FileResult(path.name, object_id, build_rows(reader(path), object_id), None)
    except Exception as error:
        return FileResult(path.name, object_id, None, f"{type(error).__name__}: {error}"[:500])


def _parse_with(approach: str, path: Path) -> FileResult:
    return parse_file(path, READERS[approach])


def iter_results(paths: list[Path], approach: str, workers: int | None = None) -> Iterator[FileResult]:
    if approach != "C":
        reader = READERS[approach]
        for path in paths:
            yield parse_file(path, reader)
        return
    workers = workers or os.cpu_count() or 1
    chunk = max(1, min(64, len(paths) // (workers * 8)))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        yield from pool.map(_parse_with, ["C"] * len(paths), paths, chunksize=chunk, buffersize=workers * 2)


def parse_files(paths: list[Path], approach: str, workers: int | None = None) -> list[FileResult]:
    return list(iter_results(paths, approach, workers))
