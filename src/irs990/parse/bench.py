from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import resource
import statistics
import subprocess
import sys
import threading
import time
from dataclasses import fields
from pathlib import Path

from irs990.parse.build import Rows
from irs990.parse.run import iter_results

APPROACHES = ("A", "B", "C")
ROUND_2_ORDERS = (("A", "B", "C"), ("B", "C", "A"), ("C", "A", "B"))
CLOCK_TICKS = os.sysconf("SC_CLK_TCK")
TABLES = tuple(f.name for f in fields(Rows) if f.name != "issues")


def rss_kb(pid: int) -> int:
    try:
        with open(f"/proc/{pid}/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1])
    except OSError:
        return 0
    return 0


def descendants(pid: int) -> list[int]:
    found: list[int] = []
    try:
        for task in os.listdir(f"/proc/{pid}/task"):
            with open(f"/proc/{pid}/task/{task}/children") as f:
                for child in f.read().split():
                    found.append(int(child))
                    found.extend(descendants(int(child)))
    except OSError:
        pass
    return found


def cpu_seconds(pid: int) -> float:
    try:
        with open(f"/proc/{pid}/stat") as f:
            fields = f.read().rsplit(")", 1)[1].split()
    except OSError:
        return 0.0
    return (int(fields[11]) + int(fields[12])) / CLOCK_TICKS


class ProcessWatcher:
    def __init__(self, interval: float = 0.02):
        self.interval = interval
        self.peak_kb = 0
        self.child_cpu: dict[int, float] = {}
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._watch, daemon=True)

    def _watch(self) -> None:
        me = os.getpid()
        while not self._stop.is_set():
            children = descendants(me)
            self.peak_kb = max(self.peak_kb, rss_kb(me) + sum(rss_kb(pid) for pid in children))
            for pid in children:
                self.child_cpu[pid] = max(self.child_cpu.get(pid, 0.0), cpu_seconds(pid))
            time.sleep(self.interval)

    def __enter__(self) -> ProcessWatcher:
        self._thread.start()
        return self

    def __exit__(self, *_) -> None:
        self._stop.set()
        self._thread.join()


def fingerprint(results) -> dict:
    digests = {table: hashlib.sha256() for table in TABLES}
    counts = dict.fromkeys(TABLES, 0)
    quarantined = 0
    for result in results:
        if result.rows is None:
            quarantined += 1
            continue
        for table, rows in result.rows.tables().items():
            counts[table] += len(rows)
            for row in rows:
                digests[table].update(repr(row).encode())
    return {
        "quarantined": quarantined,
        "rows": counts,
        "checksums": {table: d.hexdigest()[:16] for table, d in digests.items()},
    }


def run_once(approach: str, list_file: Path) -> dict:
    paths = [Path(line) for line in list_file.read_text().split()]
    before = resource.getrusage(resource.RUSAGE_SELF)
    with ProcessWatcher() as watcher:
        started = time.perf_counter()
        summary = fingerprint(iter_results(paths, approach))
        wall = time.perf_counter() - started
    after_self = resource.getrusage(resource.RUSAGE_SELF)
    cpu = (
        after_self.ru_utime
        - before.ru_utime
        + after_self.ru_stime
        - before.ru_stime
        + sum(watcher.child_cpu.values())
    )
    return {
        "approach": approach,
        "files": len(paths),
        "mb": sum(p.stat().st_size for p in paths) / 1e6,
        "wall_s": wall,
        "cpu_s": cpu,
        "peak_rss_mb": watcher.peak_kb / 1024,
        **summary,
    }


def measure(approach: str, paths: list[Path], scratch: Path) -> dict:
    list_file = scratch / f"files_{approach}_{len(paths)}.txt"
    list_file.write_text("\n".join(str(p) for p in paths))
    output = subprocess.run(
        [sys.executable, "-m", "irs990.parse.bench", "--one", approach, "--list", str(list_file)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return json.loads(output.strip().splitlines()[-1])


def warm_up(paths: list[Path]) -> None:
    for path in paths:
        path.read_bytes()


def summarize(runs: list[dict]) -> dict:
    middle = sorted(runs, key=lambda r: r["wall_s"])[len(runs) // 2]
    return {
        **{k: middle[k] for k in ("approach", "files", "mb", "quarantined", "rows", "checksums")},
        "wall_s": statistics.median(r["wall_s"] for r in runs),
        "cpu_s": statistics.median(r["cpu_s"] for r in runs),
        "peak_rss_mb": statistics.median(r["peak_rss_mb"] for r in runs),
        "files_per_s": middle["files"] / statistics.median(r["wall_s"] for r in runs),
        "mb_per_s": middle["mb"] / statistics.median(r["wall_s"] for r in runs),
        "all_wall_s": [round(r["wall_s"], 2) for r in runs],
        "same_rows_every_run": len({json.dumps(r["checksums"]) for r in runs}) == 1,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Time approaches A, B and C on the IRS 990 batch.")
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--groups", type=Path, default=Path("reports/groups.csv"))
    parser.add_argument("--out", type=Path, default=Path("reports/benchmark.json"))
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument(
        "--limit", type=int, default=None, help="use only the first N files (for a quick try)"
    )
    parser.add_argument("--one", choices=APPROACHES, help=argparse.SUPPRESS)
    parser.add_argument("--list", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    if args.one:
        print(json.dumps(run_once(args.one, args.list)))
        return

    scratch = args.out.parent / ".bench"
    scratch.mkdir(parents=True, exist_ok=True)
    with args.groups.open() as f:
        groups = list(csv.DictReader(f))
    if args.limit:
        groups = groups[: args.limit]
    by_group = {a: [args.data / r["file"] for r in groups if r["group"] == a] for a in APPROACHES}
    every_file = sorted(args.data / r["file"] for r in groups)

    report: dict = {
        "machine": {"cpus": os.cpu_count(), "python": sys.version.split()[0]},
        "round_1": {},
        "round_2": {},
    }
    for approach in APPROACHES:
        warm_up(by_group[approach])
        runs = [measure(approach, by_group[approach], scratch) for _ in range(args.repeats)]
        report["round_1"][approach] = summarize(runs)
        print(f"round 1 {approach}: {report['round_1'][approach]['all_wall_s']}", flush=True)

    warm_up(every_file)
    runs_by_approach: dict[str, list[dict]] = {a: [] for a in APPROACHES}
    for repeat in range(args.repeats):
        for approach in ROUND_2_ORDERS[repeat % len(ROUND_2_ORDERS)]:
            runs_by_approach[approach].append(measure(approach, every_file, scratch))
        print(f"round 2 repeat {repeat + 1} done", flush=True)
    for approach in APPROACHES:
        report["round_2"][approach] = summarize(runs_by_approach[approach])
    sums = {a: json.dumps(report["round_2"][a]["checksums"]) for a in APPROACHES}
    report["round_2_identical_rows"] = len(set(sums.values())) == 1

    args.out.write_text(json.dumps(report, indent=1, default=str))
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
