from __future__ import annotations

import argparse
import csv
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

GROUPS = ("A", "B", "C")
SIZE_BANDS = (
    (20_000, "under 20 KB"),
    (50_000, "20-50 KB"),
    (150_000, "50-150 KB"),
    (None, "150 KB and over"),
)


def size_band(size_bytes: int) -> str:
    for limit, label in SIZE_BANDS:
        if limit is None or size_bytes < limit:
            return label
    raise AssertionError


def assign_groups(rows: Iterable[dict], groups: tuple[str, ...] = GROUPS) -> list[dict]:
    ordered = sorted(rows, key=lambda r: (r["return_type"] or "", int(r["size_bytes"]), r["file"]))
    return [{**row, "group": groups[i % len(groups)]} for i, row in enumerate(ordered)]


def balance(assigned: list[dict], key) -> dict[str, Counter]:
    table: dict[str, Counter] = {}
    for row in assigned:
        table.setdefault(key(row), Counter())[row["group"]] += 1
    return table


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Split files into groups with the same form and size mix.")
    parser.add_argument("--inventory", type=Path, default=Path("reports/inventory.csv"))
    parser.add_argument("--out", type=Path, default=Path("reports/groups.csv"))
    args = parser.parse_args(argv)
    if not args.inventory.exists():
        raise SystemExit(f"{args.inventory} not found: run `uv run irs990-explore` first")

    with args.inventory.open() as f:
        assigned = assign_groups(csv.DictReader(f))
    with args.out.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["file", "object_id", "group", "return_type", "size_bytes"])
        writer.writeheader()
        for row in assigned:
            writer.writerow({k: row[k] for k in writer.fieldnames})

    def show(title: str, table: dict[str, Counter]) -> None:
        print(f"\n{title:<18}" + "".join(f"{g:>8}" for g in GROUPS))
        for name, counts in sorted(table.items()):
            print(f"{name:<18}" + "".join(f"{counts[g]:>8,}" for g in GROUPS))

    show("form type", balance(assigned, lambda r: r["return_type"] or "(unreadable)"))
    show("size", balance(assigned, lambda r: size_band(int(r["size_bytes"]))))
    total_mb = {g: sum(int(r["size_bytes"]) for r in assigned if r["group"] == g) / 1e6 for g in GROUPS}
    print(f"\n{'total MB':<18}" + "".join(f"{total_mb[g]:>8.1f}" for g in GROUPS))
    print(f"\nwrote {len(assigned):,} rows to {args.out}")
