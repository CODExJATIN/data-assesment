"""ElementTree on all cores (A12) against A and C, on the files A got in round 1.

Run from the project root:
  uv run python experiments/elementtree_parallel.py          # round 1's group A (needs reports/groups.csv)
  uv run python experiments/elementtree_parallel.py --all    # all files in data/
Writes reports/elementtree_parallel_<group>.json.
"""

import csv
import json
import os
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from irs990.parse import bench
from irs990.parse.run import _parse_with, iter_results

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "reports"


def parallel_elementtree(paths, approach):
    if approach != "A12":
        yield from iter_results(paths, approach)
        return
    workers = os.cpu_count() or 1
    chunk = max(1, min(64, len(paths) // (workers * 8)))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        yield from pool.map(_parse_with, ["A"] * len(paths), paths, chunksize=chunk, buffersize=workers * 2)


def one(approach: str, list_file: Path) -> None:
    bench.iter_results = parallel_elementtree
    print(json.dumps(bench.run_once(approach, list_file)))


def measure(approach: str, list_file: Path) -> dict:
    out = subprocess.run(
        [sys.executable, __file__, "--one", approach, str(list_file)],
        check=True,
        capture_output=True,
        text=True,
        cwd=ROOT,
    ).stdout
    return json.loads(out.strip().splitlines()[-1])


def main(everything: bool) -> None:
    if everything:
        name, paths = "all", sorted((ROOT / "data").glob("*.xml"))
    else:
        with open(ROOT / "reports/groups.csv") as f:
            name = "group_a"
            paths = [ROOT / "data" / r["file"] for r in csv.DictReader(f) if r["group"] == "A"]
    OUT.mkdir(exist_ok=True)
    list_file = OUT / f"{name}.txt"
    list_file.write_text("\n".join(str(p) for p in paths))
    bench.warm_up(paths)
    order = [["A", "A12", "C"], ["A12", "C", "A"], ["C", "A", "A12"]]
    runs = {a: [] for a in order[0]}
    for rotation in order:
        for approach in rotation:
            run = measure(approach, list_file)
            runs[approach].append(run)
            print(f"{approach:>4} {run['wall_s']:.2f} s", flush=True)
    result = {a: bench.summarize(r) for a, r in runs.items()}
    (OUT / f"elementtree_parallel_{name}.json").write_text(json.dumps(result, indent=1))
    print(f"\n{'':5}{'median':>8}{'3 runs':>22}{'files/s':>9}{'CPU s':>8}{'peak MB':>9}")
    for a, s in result.items():
        print(
            f"{a:>4} {s['wall_s']:7.2f}s  {str(s['all_wall_s']):>20}"
            f" {s['files_per_s']:8.0f} {s['cpu_s']:7.1f} {s['peak_rss_mb']:8.0f}"
        )
    sums = {json.dumps(s["checksums"]) for s in result.values()}
    print(
        "\nfiles",
        result["A"]["files"],
        f"{result['A']['mb']:.1f} MB",
        "| same rows in all three:",
        len(sums) == 1,
        "| quarantined:",
        {a: s["quarantined"] for a, s in result.items()},
    )


if __name__ == "__main__":
    if sys.argv[1:2] == ["--one"]:
        one(sys.argv[2], Path(sys.argv[3]))
    else:
        main("--all" in sys.argv)
