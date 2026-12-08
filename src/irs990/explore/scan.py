from __future__ import annotations

import sys
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Protocol

from irs990.xml_reader import ReturnFile, iter_return_files


class Collector(Protocol):
    def visit(self, rf: ReturnFile) -> None: ...


def scan(data_dir: Path, collectors: Iterable[Collector], progress_every: int = 2000) -> int:
    collectors = list(collectors)
    started = time.perf_counter()
    count = 0
    for rf in iter_return_files(data_dir):
        for collector in collectors:
            collector.visit(rf)
        count += 1
        if progress_every and count % progress_every == 0:
            print(f"  {count} files ({time.perf_counter() - started:.1f}s)", file=sys.stderr)
    return count
