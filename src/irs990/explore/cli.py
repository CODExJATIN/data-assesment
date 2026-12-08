from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from irs990.explore.census import PathCensusCollector
from irs990.explore.inventory import InventoryCollector
from irs990.explore.quality import QualityCollector
from irs990.explore.report import build, to_markdown
from irs990.explore.scan import scan


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Explore a batch of IRS 990 XML returns.")
    parser.add_argument("--data", type=Path, default=Path("data"), help="folder of *.xml files")
    parser.add_argument("--out", type=Path, default=Path("reports"), help="output folder")
    parser.add_argument("--batch", default=None, help="batch name for the report title")
    args = parser.parse_args(argv)

    args.out.mkdir(parents=True, exist_ok=True)
    inventory, census, quality = InventoryCollector(), PathCensusCollector(), QualityCollector()
    started = time.perf_counter()
    count = scan(args.data, [inventory, census, quality])
    elapsed = time.perf_counter() - started
    if not count:
        raise SystemExit(f"no *.xml files found in {args.data}")

    inventory.write_csv(args.out / "inventory.csv")
    census.write_csv(args.out)
    batch = args.batch or args.data.resolve().name
    inv, cs, q = inventory.summary(), census.summary(), quality.summary()
    blocks = build(batch, inv, census, cs, q, elapsed)
    (args.out / "findings.md").write_text(to_markdown(blocks))
    (args.out / "summary.json").write_text(json.dumps({"batch": batch, "blocks": blocks}, indent=1))
    print(f"scanned {count:,} files in {elapsed:.1f}s → {args.out}/findings.md, summary.json, "
          f"inventory.csv, path_census.csv, path_by_type_version.csv\n"
          f"view it with: uv run irs990-dashboard")


if __name__ == "__main__":
    main()
