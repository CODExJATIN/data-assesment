from __future__ import annotations

import csv
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from irs990.xml_reader import TRUE_VALUES, ReturnFile, find_text, iter_tag, local_name, qualify

HEADER_FIELDS = {
    "return_type": "ReturnHeader/ReturnTypeCd",
    "tax_year": "ReturnHeader/TaxYr",
    "tax_period_begin": "ReturnHeader/TaxPeriodBeginDt",
    "tax_period_end": "ReturnHeader/TaxPeriodEndDt",
    "return_ts": "ReturnHeader/ReturnTs",
    "ein": "ReturnHeader/Filer/EIN",
    "name": "ReturnHeader/Filer/BusinessName/BusinessNameLine1Txt",
    "state": "ReturnHeader/Filer/USAddress/StateAbbreviationCd",
    "country": "ReturnHeader/Filer/ForeignAddress/CountryCd",
}

COLUMNS = [
    "file", "object_id", "size_bytes", "has_bom", "error", "return_version",
    *HEADER_FIELDS, "amended", "document_count_attr", "document_count", "documents",
    "element_count",
]


def _period_days(begin: str | None, end: str | None) -> int | None:
    try:
        return (date.fromisoformat(end) - date.fromisoformat(begin)).days + 1
    except (TypeError, ValueError):
        return None


class InventoryCollector:
    def __init__(self) -> None:
        self.records: list[dict] = []

    def visit(self, rf: ReturnFile) -> None:
        rec: dict = {
            "file": rf.name,
            "object_id": rf.object_id,
            "size_bytes": rf.size_bytes,
            "has_bom": rf.has_bom,
            "error": rf.error,
        }
        if rf.ok:
            root = rf.root
            rec["return_version"] = root.get("returnVersion")
            for key, path in HEADER_FIELDS.items():
                rec[key] = find_text(root, path)
            rec["amended"] = any(
                (el.text or "").strip() in TRUE_VALUES for el in iter_tag(root, "AmendedReturnInd")
            )
            data = root.find(qualify("ReturnData"))
            docs = [local_name(c.tag) for c in data] if data is not None else []
            rec["document_count_attr"] = data.get("documentCnt") if data is not None else None
            rec["document_count"] = len(docs)
            rec["documents"] = "|".join(docs)
            rec["element_count"] = sum(1 for _ in root.iter())
        self.records.append(rec)

    def write_csv(self, path: Path) -> None:
        with path.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=COLUMNS)
            writer.writeheader()
            for rec in self.records:
                writer.writerow({k: rec.get(k) for k in COLUMNS})

    def summary(self) -> dict:
        recs = self.records
        ok = [r for r in recs if not r["error"]]
        sizes = sorted(r["size_bytes"] for r in recs)
        n = len(sizes)

        def pct(p: float) -> int:
            return sizes[min(n - 1, int(p * n))] if n else 0

        by_ein: dict[str, list[dict]] = defaultdict(list)
        for r in ok:
            by_ein[r["ein"]].append(r)
        multi = {e: rs for e, rs in by_ein.items() if len(rs) > 1}
        multi_kinds: Counter = Counter()
        for rs in multi.values():
            periods = {r["tax_period_end"] for r in rs}
            types = {r["return_type"] for r in rs}
            if len(types) > 1 and len(periods) == 1:
                multi_kinds["different form, same period (e.g. 990 + 990T)"] += 1
            elif len(periods) > 1 and len(types) == 1:
                multi_kinds["same form, different periods"] += 1
            elif len(types) > 1:
                multi_kinds["different forms and periods"] += 1
            elif any(r["amended"] for r in rs):
                multi_kinds["same form and period, amended involved"] += 1
            else:
                multi_kinds["same form and period, no amendment flag"] += 1
        business_key = Counter((r["ein"], r["tax_period_end"], r["return_type"]) for r in ok)

        doc_presence = Counter(d for r in ok for d in set(r["documents"].split("|")) if d)
        main_form = {"990": "IRS990", "990EZ": "IRS990EZ", "990PF": "IRS990PF", "990T": "IRS990T"}

        period_days = [_period_days(r["tax_period_begin"], r["tax_period_end"]) for r in ok]
        taxyr_vs_begin = Counter(
            "match" if r["tax_year"] == (r["tax_period_begin"] or "")[:4] else "mismatch" for r in ok
        )
        mismatch_short = sum(
            1
            for r, d in zip(ok, period_days, strict=True)
            if r["tax_year"] != (r["tax_period_begin"] or "")[:4] and d is not None and d < 360
        )

        return {
            "files": n,
            "parse_errors": [(r["file"], r["error"]) for r in recs if r["error"]],
            "filename_pattern_ok": sum(1 for r in recs if r["object_id"]),
            "has_bom": sum(1 for r in recs if r["has_bom"]),
            "total_bytes": sum(sizes),
            "size_quantiles": {
                "min": sizes[0] if n else 0, "p25": pct(0.25), "median": pct(0.5),
                "p75": pct(0.75), "p95": pct(0.95), "p99": pct(0.99),
                "max": sizes[-1] if n else 0,
            },
            "largest_files": sorted(
                ((r["file"], r["size_bytes"], r.get("return_type")) for r in recs),
                key=lambda t: -t[1],
            )[:5],
            "element_count": {
                "min": min((r["element_count"] for r in ok), default=0),
                "median": sorted(r["element_count"] for r in ok)[len(ok) // 2] if ok else 0,
                "max": max((r["element_count"] for r in ok), default=0),
            },
            "return_type": Counter(r["return_type"] for r in ok),
            "return_version": Counter(r["return_version"] for r in ok),
            "type_version": Counter((r["return_type"], r["return_version"]) for r in ok),
            "tax_year": Counter(r["tax_year"] for r in ok),
            "schema_year_eq_tax_year": sum(
                1 for r in ok if (r["return_version"] or "")[:4] == r["tax_year"]
            ),
            "taxyr_vs_period_begin": taxyr_vs_begin,
            "taxyr_mismatch_short_period": mismatch_short,
            "short_periods": sum(1 for d in period_days if d is not None and d < 360),
            "period_end_month": Counter((r["tax_period_end"] or "")[:7] for r in ok),
            "filed_month": Counter((r["return_ts"] or "")[:7] for r in ok),
            "amended": sum(1 for r in ok if r["amended"]),
            "distinct_ein": len(by_ein),
            "eins_with_multiple_files": len(multi),
            "max_files_per_ein": max((len(rs) for rs in by_ein.values()), default=0),
            "multi_file_kinds": multi_kinds,
            "business_key_duplicates": sum(1 for c in business_key.values() if c > 1),
            "ein_bad_format": sum(
                1 for r in ok if not (r["ein"] and r["ein"].isdigit() and len(r["ein"]) == 9)
            ),
            "foreign_filers": sum(1 for r in ok if r["country"]),
            "document_count_mismatch": sum(
                1 for r in ok if str(r["document_count"]) != (r["document_count_attr"] or "")
            ),
            "main_form_missing": sum(
                1 for r in ok if main_form.get(r["return_type"], "") not in r["documents"].split("|")
            ),
            "document_presence": doc_presence,
            "distinct_documents": len(doc_presence),
        }
