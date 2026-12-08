from __future__ import annotations

import csv
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

from irs990.xml_reader import ReturnFile, find_text, local_name

_INT = re.compile(r"^-?\d+$")
_DEC = re.compile(r"^-?\d+\.\d+$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DATETIME = re.compile(r"^\d{4}-\d{2}-\d{2}T")
MAIN_FORMS = {"990": "IRS990", "990EZ": "IRS990EZ", "990PF": "IRS990PF", "990T": "IRS990T"}


def value_type(value: str) -> str:
    if value in ("X", "true", "false"):
        return "bool"
    if _INT.match(value):
        return "int"
    if _DEC.match(value):
        return "decimal"
    if _DATE.match(value):
        return "date"
    if _DATETIME.match(value):
        return "datetime"
    return "text"


class _PathStats:
    __slots__ = ("files", "occurrences", "max_per_file", "repeats_files", "is_leaf",
                 "types", "samples", "max_len", "by_type")

    def __init__(self) -> None:
        self.files = 0
        self.occurrences = 0
        self.max_per_file = 0
        self.repeats_files = 0
        self.is_leaf = False
        self.types: Counter = Counter()
        self.samples: list[str] = []
        self.max_len = 0
        self.by_type: Counter = Counter()


def _walk(el: ET.Element, prefix: str, counts: Counter, values: dict) -> None:
    for child in el:
        path = f"{prefix}/{local_name(child.tag)}"
        counts[path] += 1
        if len(child):
            _walk(child, path, counts, values)
        else:
            samples = values[path]
            text = (child.text or "").strip()
            if text and len(samples) < 3:
                samples.append(text)


class PathCensusCollector:
    def __init__(self) -> None:
        self.stats: dict[str, _PathStats] = defaultdict(_PathStats)
        self.by_version: Counter = Counter()
        self.groups: Counter = Counter()

    def visit(self, rf: ReturnFile) -> None:
        if not rf.ok:
            return
        root = rf.root
        rtype = find_text(root, "ReturnHeader/ReturnTypeCd") or ""
        version = root.get("returnVersion") or ""
        self.groups[(rtype, version)] += 1
        counts: Counter = Counter({"Return": 1})
        values: dict[str, list[str]] = defaultdict(list)
        _walk(root, "Return", counts, values)
        for path, n in counts.items():
            s = self.stats[path]
            s.files += 1
            s.occurrences += n
            s.max_per_file = max(s.max_per_file, n)
            parent = path.rpartition("/")[0]
            if parent and n > counts[parent]:
                s.repeats_files += 1
            s.by_type[rtype] += 1
            self.by_version[(path, rtype, version)] += 1
        for path, vals in values.items():
            s = self.stats[path]
            s.is_leaf = True
            for v in vals:
                s.types[value_type(v)] += 1
                s.max_len = max(s.max_len, len(v))
                if len(s.samples) < 5 and v[:60] not in s.samples:
                    s.samples.append(v[:60])

    def type_totals(self) -> Counter:
        totals: Counter = Counter()
        for (rtype, _), n in self.groups.items():
            totals[rtype] += n
        return totals

    def write_csv(self, out_dir: Path) -> None:
        total = sum(self.groups.values())
        rtypes = sorted(self.type_totals())
        with (out_dir / "path_census.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["path", "depth", "element", "files", "pct_files", "occurrences",
                        "max_per_file", "repeats_files", "is_leaf", "dominant_type", "types",
                        "max_len", "samples", *[f"files_{t}" for t in rtypes]])
            for path in sorted(self.stats):
                s = self.stats[path]
                w.writerow([
                    path, path.count("/") + 1, path.rsplit("/", 1)[-1], s.files,
                    round(100 * s.files / total, 2) if total else 0, s.occurrences,
                    s.max_per_file, s.repeats_files, int(s.is_leaf),
                    s.types.most_common(1)[0][0] if s.types else "", json.dumps(dict(s.types)),
                    s.max_len, json.dumps(s.samples), *[s.by_type.get(t, 0) for t in rtypes],
                ])
        with (out_dir / "path_by_type_version.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["path", "return_type", "version", "files", "group_files", "pct"])
            for (path, rtype, version), n in sorted(self.by_version.items()):
                g = self.groups[(rtype, version)]
                w.writerow([path, rtype, version, n, g, round(100 * n / g, 2)])

    def repeating_groups(self) -> list[dict]:
        repeating = {p for p, s in self.stats.items() if s.repeats_files}
        roots = sorted(p for p in repeating
                       if not any(p.startswith(q + "/") for q in repeating if q != p))
        out = []
        for p in roots:
            s = self.stats[p]
            leaves = sum(1 for q, t in self.stats.items() if q.startswith(p + "/") and t.is_leaf)
            out.append({"path": p, "files": s.files, "rows": s.occurrences,
                        "max_per_file": s.max_per_file, "leaf_fields": leaves})
        return sorted(out, key=lambda r: -r["rows"])

    def coverage_buckets(self) -> dict[str, Counter]:
        totals = self.type_totals()
        out: dict[str, Counter] = {}
        for rtype, form in MAIN_FORMS.items():
            if not totals[rtype]:
                continue
            prefix = f"Return/ReturnData/{form}/"
            buckets: Counter = Counter()
            for p, s in self.stats.items():
                if s.is_leaf and p.startswith(prefix):
                    c = s.by_type[rtype] / totals[rtype]
                    buckets[">=90%" if c >= .9 else "50-90%" if c >= .5 else "10-50%" if c >= .1
                            else "1-10%" if c >= .01 else "<1%"] += 1
            out[form] = buckets
        return out

    def version_drift(self, min_group: int = 40, min_cov: float = 0.2) -> dict[str, dict]:
        cov: dict[tuple[str, str], dict[str, float]] = defaultdict(dict)
        for (path, rtype, version), n in self.by_version.items():
            cov[(path, rtype)][version] = n / self.groups[(rtype, version)]
        out = {}
        for rtype in MAIN_FORMS:
            versions = sorted(v for (t, v), n in self.groups.items() if t == rtype and n >= min_group)
            if len(versions) < 2:
                continue
            hits = []
            for (path, t), d in cov.items():
                if t != rtype:
                    continue
                c = [d.get(v, 0.0) for v in versions]
                if max(c) >= min_cov and min(c) == 0:
                    hits.append((path, c))
            hits.sort(key=lambda h: -max(h[1]))
            out[rtype] = {"versions": versions, "paths": hits}
        return out

    def find(self, rtype: str, path_regex: str, min_cov: float = 0.3) -> list[tuple[str, float]]:
        total = self.type_totals()[rtype]
        prefix = f"Return/ReturnData/{MAIN_FORMS[rtype]}/"
        pat = re.compile(path_regex)
        hits = [(p, s.by_type[rtype] / total) for p, s in self.stats.items()
                if total and s.is_leaf and p.startswith(prefix)
                and pat.fullmatch(p[len(prefix):]) and s.by_type[rtype] / total >= min_cov]
        return sorted(hits, key=lambda h: -h[1])

    def summary(self) -> dict:
        leaf = [s for s in self.stats.values() if s.is_leaf]
        dominant = Counter(s.types.most_common(1)[0][0] for s in leaf if s.types)
        return {
            "distinct_paths": len(self.stats),
            "leaf_paths": len(leaf),
            "max_depth": max((p.count("/") + 1 for p in self.stats), default=0),
            "leaf_dominant_types": dominant,
            "coverage_buckets": self.coverage_buckets(),
            "repeating_groups": self.repeating_groups(),
            "version_drift": self.version_drift(),
        }
