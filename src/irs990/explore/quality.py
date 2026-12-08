from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field

from irs990.xml_reader import ReturnFile, find_text, iter_tag, local_name, qualify

_INT = re.compile(r"^-?\d+$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_NA_WEBSITE = re.compile(r"(?i)^(n/?a|none|0|-+|na|no website|not applicable)$")

Values = dict[str, int | None]


@dataclass
class Check:
    name: str
    return_type: str
    fields: dict[str, str]
    rule: Callable[[Values], bool]
    compared: int = 0
    failed: list[str] = field(default_factory=list)


def _checks() -> list[Check]:
    return [
        Check("Part I revenue = Part VIII total revenue", "990",
              {"a": "IRS990/CYTotalRevenueAmt", "b": "IRS990/TotalRevenueGrp/TotalRevenueColumnAmt"},
              lambda v: v["a"] == v["b"]),
        Check("revenue - expenses = reported difference", "990",
              {"r": "IRS990/CYTotalRevenueAmt", "e": "IRS990/CYTotalExpensesAmt",
               "d": "IRS990/CYRevenuesLessExpensesAmt"},
              lambda v: v["r"] - v["e"] == v["d"]),
        Check("assets - liabilities = net assets (EOY)", "990",
              {"a": "IRS990/TotalAssetsEOYAmt", "l": "IRS990/TotalLiabilitiesEOYAmt",
               "n": "IRS990/NetAssetsOrFundBalancesEOYAmt"},
              lambda v: v["a"] - v["l"] == v["n"]),
        Check("revenue - expenses = excess/deficit", "990EZ",
              {"r": "IRS990EZ/TotalRevenueAmt", "e": "IRS990EZ/TotalExpensesAmt",
               "d": "IRS990EZ/ExcessOrDeficitForYearAmt"},
              lambda v: v["r"] - v["e"] == v["d"]),
        Check("FMV assets (header) = balance sheet FMV assets", "990PF",
              {"a": "IRS990PF/FMVAssetsEOYAmt",
               "b": "IRS990PF/Form990PFBalanceSheetsGrp/TotalAssetsEOYFMVAmt"},
              lambda v: v["a"] == v["b"]),
    ]


HEADLINE = {
    "990": {"revenue": "IRS990/CYTotalRevenueAmt", "expenses": "IRS990/CYTotalExpensesAmt",
            "assets_eoy": "IRS990/TotalAssetsEOYAmt",
            "net_assets_eoy": "IRS990/NetAssetsOrFundBalancesEOYAmt"},
    "990EZ": {"revenue": "IRS990EZ/TotalRevenueAmt", "expenses": "IRS990EZ/TotalExpensesAmt",
              "assets_eoy": "IRS990EZ/Form990TotalAssetsGrp/EOYAmt",
              "net_assets_eoy": "IRS990EZ/NetAssetsOrFundBalancesEOYAmt"},
    "990PF": {"revenue": "IRS990PF/AnalysisOfRevenueAndExpenses/TotalRevAndExpnssAmt",
              "expenses": "IRS990PF/AnalysisOfRevenueAndExpenses/TotalExpensesRevAndExpnssAmt",
              "assets_eoy": "IRS990PF/Form990PFBalanceSheetsGrp/TotalAssetsEOYAmt",
              "net_assets_eoy": "IRS990PF/Form990PFBalanceSheetsGrp/TotNetAstOrFundBalancesEOYAmt"},
}


def _int(text: str | None) -> int | None:
    return int(text) if text is not None and _INT.match(text) else None


class QualityCollector:
    def __init__(self) -> None:
        self.files = Counter()
        self.bool_spellings = Counter()
        self.non_numeric_amounts: Counter = Counter()
        self.bad_dates: Counter = Counter()
        self.zip_formats = Counter()
        self.zip_leading_zero = 0
        self.ein_leading_zero = 0
        self.name_case = Counter()
        self.name_untrimmed = 0
        self.name_has_line2 = 0
        self.website = Counter()
        self.website_examples: dict[str, list[str]] = defaultdict(list)
        self.schedule_promises = Counter()
        self.unmatched_references = Counter()
        self.headline = Counter()
        self.officer_rows = Counter()
        self.officer_institution_rows = 0
        self.checks = _checks()

    def visit(self, rf: ReturnFile) -> None:
        if not rf.ok:
            return
        root = rf.root
        rtype = find_text(root, "ReturnHeader/ReturnTypeCd") or ""
        self.files[rtype] += 1
        data = root.find(qualify("ReturnData"))
        attached = {local_name(c.tag) for c in data} if data is not None else set()

        for el in root.iter():
            tag = local_name(el.tag)
            text = (el.text or "").strip()
            if len(el) or not text:
                continue
            if tag.endswith("Ind"):
                self.bool_spellings[text] += 1
                ref = el.get("referenceDocumentName")
                if ref and text in ("X", "true", "1"):
                    for doc in ref.split():
                        if not doc.startswith("IRS990Schedule"):
                            self.unmatched_references[doc] += 1
                            continue
                        state = "attached" if doc in attached else "missing"
                        self.schedule_promises[(doc, state)] += 1
            elif tag.endswith("Amt") and not _INT.match(text):
                self.non_numeric_amounts[(tag, text[:30])] += 1
            elif tag.endswith("Dt") and not _DATE.match(text):
                self.bad_dates[(tag, text[:30])] += 1
            elif tag == "WebsiteAddressTxt":
                kind = ("placeholder" if _NA_WEBSITE.match(text)
                        else "with scheme" if re.match(r"(?i)https?://", text)
                        else "bare domain" if "." in text and " " not in text else "other")
                self.website[kind] += 1
                if len(self.website_examples[kind]) < 5:
                    self.website_examples[kind].append(text)

        self._profile_filer(root)
        self._profile_headline(root, rtype)
        self._profile_officers(root)
        for check in self.checks:
            if check.return_type != rtype or data is None:
                continue
            values = {k: _int(find_text(data, p)) for k, p in check.fields.items()}
            if any(v is None for v in values.values()):
                continue
            check.compared += 1
            if not check.rule(values):
                check.failed.append(rf.name)

    def _profile_filer(self, root) -> None:
        zip_code = find_text(root, "ReturnHeader/Filer/USAddress/ZIPCd")
        if zip_code:
            self.zip_formats["5 digits" if re.fullmatch(r"\d{5}", zip_code)
                             else "9 digits" if re.fullmatch(r"\d{9}", zip_code)
                             else "5-4" if re.fullmatch(r"\d{5}-\d{4}", zip_code) else "other"] += 1
            self.zip_leading_zero += zip_code.startswith("0")
        ein = find_text(root, "ReturnHeader/Filer/EIN") or ""
        self.ein_leading_zero += ein.startswith("0")
        name_el = root.find(qualify("ReturnHeader/Filer/BusinessName/BusinessNameLine1Txt"))
        raw = name_el.text if name_el is not None and name_el.text else ""
        self.name_case["UPPER" if raw.isupper() else "lower" if raw.islower() else "Mixed"] += 1
        self.name_untrimmed += raw != raw.strip() or "  " in raw
        self.name_has_line2 += (
            root.find(qualify("ReturnHeader/Filer/BusinessName/BusinessNameLine2Txt")) is not None
        )

    def _profile_headline(self, root, rtype: str) -> None:
        for fname, path in HEADLINE.get(rtype, {}).items():
            value = _int(find_text(root, f"ReturnData/{path}"))
            if value is None:
                self.headline[(rtype, fname, "missing")] += 1
            elif value == 0:
                self.headline[(rtype, fname, "zero")] += 1
            elif value < 0:
                self.headline[(rtype, fname, "negative")] += 1

    def _profile_officers(self, root) -> None:
        sources = {
            "990 Part VII": "Form990PartVIISectionAGrp",
            "990EZ officers": "OfficerDirectorTrusteeEmplGrp",
            "990PF officers": "OfficerDirTrstKeyEmplGrp",
        }
        for source, tag in sources.items():
            for row in iter_tag(root, tag):
                self.officer_rows[source] += 1
                has_person = any(local_name(c.tag) == "PersonNm" for c in row)
                has_business = any(local_name(c.tag) == "BusinessName" for c in row)
                self.officer_institution_rows += has_business and not has_person

    def summary(self) -> dict:
        return {
            "bool_spellings": self.bool_spellings,
            "non_numeric_amounts": self.non_numeric_amounts,
            "bad_dates": self.bad_dates,
            "zip_formats": self.zip_formats,
            "zip_leading_zero": self.zip_leading_zero,
            "ein_leading_zero": self.ein_leading_zero,
            "name_case": self.name_case,
            "name_untrimmed": self.name_untrimmed,
            "name_has_line2": self.name_has_line2,
            "website": self.website,
            "website_examples": dict(self.website_examples),
            "schedule_promises": self.schedule_promises,
            "unmatched_references": self.unmatched_references,
            "headline": self.headline,
            "files_by_type": self.files,
            "officer_rows": self.officer_rows,
            "officer_institution_rows": self.officer_institution_rows,
            "checks": [(c.name, c.return_type, c.compared, len(c.failed), c.failed[:3])
                       for c in self.checks],
        }
