from __future__ import annotations

import json
from dataclasses import dataclass, field

from irs990.parse import mapping as m
from irs990.parse.clean import (
    CLEANERS,
    CleaningError,
    blank_placeholder,
    is_placeholder_name,
    is_placeholder_recipient,
    match_name,
    normalize_name,
    normalize_website,
    split_zip,
    upper_text,
)
from irs990.parse.record import Record

DATA = m.DATA


@dataclass
class Issue:
    rule: str
    table_name: str | None
    row_seq: int | None
    detail: str


@dataclass
class Rows:
    filing: dict
    person: list[dict] = field(default_factory=list)
    grant: list[dict] = field(default_factory=list)
    related_organization: list[dict] = field(default_factory=list)
    line: list[dict] = field(default_factory=list)
    leftout_document: list[dict] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)

    def tables(self) -> dict[str, list[dict]]:
        return {
            "filing": [self.filing],
            "person": self.person,
            "grant": self.grant,
            "related_organization": self.related_organization,
            "line": self.line,
            "leftout_document": self.leftout_document,
        }


PART_CHECKS = [
    (
        "revenue_part_i_ne_part_viii",
        "total_revenue",
        "IRS990/TotalRevenueGrp/TotalRevenueColumnAmt",
        "amount",
    ),
    (
        "part_ix_total_ne_part_i_expenses",
        "total_expenses",
        "IRS990/TotalFunctionalExpensesGrp/TotalAmt",
        "amount",
    ),
    ("board_count_part_i_ne_part_vi", "board_voting_members", "IRS990/VotingMembersGoverningBodyCnt", "int"),
]


FREE_TEXT = {
    "filing": ["mission", "name_line2", "preparer_firm_name"],
    "person": ["name", "title", "services"],
    "grant": ["recipient_name", "purpose", "assistance_type", "non_cash_description", "valuation_method"],
    "related_organization": ["name", "primary_activity"],
    "line": ["description"],
}


def blank_placeholders(rows: Rows) -> None:
    for table, items in rows.tables().items():
        for row in items:
            for column in FREE_TEXT.get(table, []):
                if column in row:
                    row[column] = blank_placeholder(row[column])


class Node:
    def __init__(self) -> None:
        self.attributes: dict[str, str] = {}
        self.children: dict[str, dict[int, Node]] = {}
        self.text: str | None = None

    def child(self, step: str) -> Node:
        tag, _, index = step.rstrip("]").partition("[")
        return self.children.setdefault(tag, {}).setdefault(int(index or 0), Node())

    def to_json(self):
        if not self.attributes and not self.children:
            return self.text
        out: dict = {f"@{k}": v for k, v in self.attributes.items()}
        if self.text is not None:
            out["#text"] = self.text
        for tag, items in self.children.items():
            values = [items[i].to_json() for i in sorted(items)]
            out[tag] = values if len(values) > 1 else values[0]
        return out


def to_json(values: dict[str, str]):
    root = Node()
    for key, value in values.items():
        node = root
        steps = key.split("/")
        for step in steps[:-1]:
            node = node.child(step)
        if steps[-1].startswith("@"):
            node.attributes[steps[-1][1:]] = value
        else:
            node.child(steps[-1]).text = value
    return root.to_json()


class NotAReturn(ValueError):
    pass


class Builder:
    def __init__(self, record: Record, object_id: str):
        self.record = record
        self.object_id = object_id
        self.issues: list[Issue] = []

    def clean(self, raw: str | None, kind: str, column: str, table: str, seq: int | None = None):
        if raw is None:
            return None
        try:
            return CLEANERS[kind](raw)
        except CleaningError:
            self.issues.append(Issue("value_not_converted", table, seq, f"{column}={raw!r} is not {kind}"))
            return None

    def value(self, item: Record, path: str, kind: str, column: str, table: str, seq: int | None = None):
        return self.clean(item.get(path), kind, column, table, seq)

    def build(self) -> Rows:
        return_type = self.record.get(f"{m.HEADER}/ReturnTypeCd")
        if return_type is None:
            raise NotAReturn("no ReturnHeader/ReturnTypeCd")
        rows = Rows(filing=self.filing(return_type))
        rows.person = self.people()
        rows.grant = self.grants()
        rows.related_organization = self.related()
        rows.line = self.lines()
        rows.leftout_document = self.leftout_documents()
        rows.issues = self.issues
        blank_placeholders(rows)
        return rows

    def leftout_documents(self) -> list[dict]:
        rows = []
        for name in self.record.children(DATA):
            if name in m.EXTRACTED_DOCUMENTS:
                continue
            for seq, item in enumerate(self.record.items(f"{DATA}/{name}"), start=1):
                rows.append(
                    {
                        "object_id": self.object_id,
                        "document_name": name,
                        "seq": seq,
                        "content": json.dumps(to_json(item.values), separators=(",", ":")),
                    }
                )
        return rows

    def filing(self, return_type: str) -> dict:
        record = self.record
        row: dict = {name: None for name in m.DERIVED_FILING_COLUMNS}
        for column in m.FILING_COLUMNS:
            path = column.paths.get(return_type) or column.paths.get("*")
            if path is None:
                row[column.name] = None
                continue
            full = path if path.startswith(m.HEADER) else f"{DATA}/{path}"
            row[column.name] = self.clean(record.get(full), column.kind, column.name, "filing")

        row["object_id"] = self.object_id
        row["return_version"] = record.get("@returnVersion")
        row["document_count"] = self.clean(
            record.get(f"{DATA}/@documentCnt"), "int", "document_count", "filing"
        )
        row["documents"] = record.children(DATA)
        row["name_normalized"] = normalize_name(row["name"]) if row["name"] else None

        begin, end = row["tax_period_begin"], row["tax_period_end"]
        if begin and end:
            row["period_days"] = (end - begin).days + 1
            row["is_short_period"] = row["period_days"] < 360

        row["is_amended"] = any(
            self.clean(raw, "bool", "is_amended", "filing")
            for form in m.MAIN_FORM.values()
            for raw in record.all(f"{DATA}/{form}/AmendedReturnInd")
        )

        row.update(self.address(record, f"{m.HEADER}/Filer/", "filing"))
        row["website"] = normalize_website(row["website_raw"])

        flags = [
            label
            for tag, label in m.CHARITY_TYPES.items()
            if self.clean(record.get(f"{DATA}/IRS990ScheduleA/{tag}"), "bool", tag, "filing")
        ]
        row["charity_type"] = flags[0] if len(flags) == 1 else None
        if len(flags) > 1:
            self.issues.append(Issue("charity_type_not_unique", "filing", None, ", ".join(flags)))

        if return_type == "990":
            methods = [
                name
                for name, path in m.ACCOUNTING_METHOD.items()
                if self.clean(record.get(f"{DATA}/{path}"), "bool", name, "filing")
            ]
            row["accounting_method"] = methods[0] if len(methods) == 1 else None

        if return_type == "990EZ":
            row["liabilities_derived"] = False
            if row["total_liabilities_eoy"] is None and row["total_assets_eoy"] is not None:
                if row["total_assets_eoy"] == row["net_assets_eoy"]:
                    row["total_liabilities_eoy"] = 0
                    row["liabilities_derived"] = True
                else:
                    self.issues.append(
                        Issue(
                            "ez_liabilities_blank_balance_off",
                            "filing",
                            None,
                            f"assets {row['total_assets_eoy']}, liabilities blank, "
                            f"net assets {row['net_assets_eoy']}",
                        )
                    )
        if return_type == "990":
            self.compare_parts(row)
        return row

    def compare_parts(self, row: dict) -> None:
        for rule, column, path, kind in PART_CHECKS:
            other = self.clean(self.record.get(f"{DATA}/{path}"), kind, path, "filing")
            if row[column] is not None and other is not None and row[column] != other:
                self.issues.append(Issue(rule, "filing", None, f"{column} {row[column]:,}, {path} {other:,}"))

    def people(self) -> list[dict]:
        people: list[dict] = []
        sources = [
            ("990_part_vii", "IRS990/Form990PartVIISectionAGrp", self.part_vii_person),
            ("990ez", "IRS990EZ/OfficerDirectorTrusteeEmplGrp", self.officer_person),
            ("990pf", "IRS990PF/OfficerDirTrstKeyEmplInfoGrp/OfficerDirTrstKeyEmplGrp", self.officer_person),
            ("990ez_highest_paid", "IRS990EZ/CompensationHighestPaidEmplGrp", self.highest_paid_person),
            (
                "990pf_highest_paid",
                "IRS990PF/OfficerDirTrstKeyEmplInfoGrp/CompensationHighestPaidEmplGrp",
                self.highest_paid_person,
            ),
            ("contractor", "IRS990/ContractorCompensationGrp", self.contractor),
            ("990ez_contractor", "IRS990EZ/CompensationOfHghstPdCntrctGrp", self.other_contractor),
            (
                "990pf_contractor",
                "IRS990PF/OfficerDirTrstKeyEmplInfoGrp/CompensationOfHghstPdCntrctGrp",
                self.other_contractor,
            ),
        ]
        for source, path, make in sources:
            seq = 0
            for item in self.record.items(f"{DATA}/{path}"):
                row = make(item, seq + 1)
                if row is None:
                    continue
                seq += 1
                people.append(
                    {
                        **dict.fromkeys(m.PERSON_COLUMNS),
                        **row,
                        "object_id": self.object_id,
                        "source": source,
                        "seq": seq,
                    }
                )
        self.attach_schedule_j(people)
        return people

    def name_of(
        self, item: Record, business: str = "BusinessName/BusinessNameLine1Txt", person: str = "PersonNm"
    ) -> tuple[str | None, bool]:
        if item.get(person) is not None:
            return item.get(person), False
        if item.get(business) is not None:
            return item.get(business), True
        return None, False

    def part_vii_person(self, item: Record, seq: int) -> dict:
        name, institution = self.name_of(item)
        row = {
            "name": name,
            "is_institution": institution,
            "title": item.get("TitleTxt"),
            "avg_hours_per_week": self.value(
                item, "AverageHoursPerWeekRt", "decimal", "avg_hours_per_week", "person", seq
            ),
            "comp_from_org": self.value(
                item, "ReportableCompFromOrgAmt", "amount", "comp_from_org", "person", seq
            ),
            "comp_from_related_orgs": self.value(
                item, "ReportableCompFromRltdOrgAmt", "amount", "comp_from_related_orgs", "person", seq
            ),
            "other_comp": self.value(item, "OtherCompensationAmt", "amount", "other_comp", "person", seq),
        }
        for column, tag in m.PART_VII_FLAGS.items():
            row[column] = bool(self.value(item, tag, "bool", column, "person", seq))
        return row

    def officer_person(self, item: Record, seq: int) -> dict:
        name, institution = self.name_of(item)
        return {
            "name": name,
            "is_institution": institution,
            "title": item.get("TitleTxt"),
            "avg_hours_per_week": self.value(
                item, "AverageHrsPerWkDevotedToPosRt", "decimal", "avg_hours_per_week", "person", seq
            ),
            "comp_from_org": self.value(item, "CompensationAmt", "amount", "comp_from_org", "person", seq),
            "other_comp": self.value(
                item, "EmployeeBenefitProgramAmt", "amount", "other_comp", "person", seq
            ),
            "expense_allowance": self.value(
                item, "ExpenseAccountOtherAllwncAmt", "amount", "expense_allowance", "person", seq
            ),
        }

    def highest_paid_person(self, item: Record, seq: int) -> dict | None:
        name = item.get("PersonNm")
        if is_placeholder_name(name):
            return None
        hours = item.get("AverageHoursPerWeekRt") or item.get("AverageHrsPerWkDevotedToPosRt")
        return {
            "name": name,
            "is_institution": False,
            "title": item.get("TitleTxt"),
            "avg_hours_per_week": self.clean(hours, "decimal", "avg_hours_per_week", "person", seq),
            "is_highest_compensated": True,
            "comp_from_org": self.value(item, "CompensationAmt", "amount", "comp_from_org", "person", seq),
            "other_comp": self.value(item, "EmployeeBenefitsAmt", "amount", "other_comp", "person", seq),
            "expense_allowance": self.value(
                item, "ExpenseAccountAmt", "amount", "expense_allowance", "person", seq
            ),
        }

    def address(self, item: Record, prefix: str, table: str, seq: int | None = None) -> dict:
        us, foreign = f"{prefix}USAddress", f"{prefix}ForeignAddress"
        zip5 = zip4 = None
        zip_raw = item.get(f"{us}/ZIPCd")
        if zip_raw is not None:
            try:
                zip5, zip4 = split_zip(zip_raw)
            except CleaningError:
                self.issues.append(Issue("value_not_converted", table, seq, f"zip={zip_raw!r}"))
        is_us = item.has(us)
        return {
            "address_line1": item.get(f"{us}/AddressLine1Txt") or item.get(f"{foreign}/AddressLine1Txt"),
            "city": upper_text(blank_placeholder(item.get(f"{us}/CityNm") or item.get(f"{foreign}/CityNm"))),
            "state": item.get(f"{us}/StateAbbreviationCd"),
            "province": upper_text(item.get(f"{foreign}/ProvinceOrStateNm")),
            "zip5": zip5,
            "zip4": zip4,
            "foreign_postal_code": item.get(f"{foreign}/ForeignPostalCd"),
            "country": "US" if is_us else item.get(f"{foreign}/CountryCd"),
        }

    def recipient_address(self, item: Record, prefix: str, seq: int) -> dict:
        address = self.address(item, prefix, "grant", seq)
        del address["address_line1"]
        return {f"recipient_{k}": v for k, v in address.items()}

    def contractor(self, item: Record, seq: int) -> dict:
        name, institution = self.name_of(
            item, "ContractorName/BusinessName/BusinessNameLine1Txt", "ContractorName/PersonNm"
        )
        return {
            "name": name,
            "is_institution": institution,
            "services": item.get("ServicesDesc"),
            "comp_from_org": self.value(item, "CompensationAmt", "amount", "comp_from_org", "person", seq),
            **self.address(item, "ContractorAddress/", "person", seq),
        }

    def other_contractor(self, item: Record, seq: int) -> dict:
        name, institution = self.name_of(item)
        return {
            "name": name,
            "is_institution": institution,
            "services": item.get("ServiceTypeTxt"),
            "comp_from_org": self.value(item, "CompensationAmt", "amount", "comp_from_org", "person", seq),
            **self.address(item, "", "person", seq),
        }

    def attach_schedule_j(self, people: list[dict]) -> None:
        entries = self.record.items(f"{DATA}/IRS990ScheduleJ/RltdOrgOfficerTrstKeyEmplGrp")
        if not entries:
            return
        part_vii = [p for p in people if p["source"] == "990_part_vii"]
        taken: set[int] = set()
        unmatched = 0
        for position, item in enumerate(entries, start=1):
            name, _ = self.name_of(item)
            target = self.find_person(part_vii, taken, name)
            values = {"sj_name": name, "sj_title": item.get("TitleTxt")}
            for column, tag in m.SCHEDULE_J_AMOUNTS.items():
                values[column] = self.value(item, tag, "amount", column, "person", position)
            if target is not None:
                taken.add(id(target))
                target.update(values)
                continue
            unmatched += 1
            people.append(
                {
                    **dict.fromkeys(m.PERSON_COLUMNS),
                    **values,
                    "object_id": self.object_id,
                    "source": "sched_j",
                    "seq": unmatched,
                }
            )
            self.issues.append(Issue("schedule_j_name_not_in_part_vii", "person", unmatched, f"{name!r}"))

    @staticmethod
    def find_person(candidates: list[dict], taken: set[int], name: str | None) -> dict | None:
        if name is None:
            return None
        for same in (
            lambda p: normalize_name(p) == normalize_name(name),
            lambda p: match_name(p) == match_name(name),
        ):
            for person in candidates:
                if id(person) not in taken and person["name"] and same(person["name"]):
                    return person
        return None

    def grants(self) -> list[dict]:
        grants: list[dict] = []
        for seq, item in enumerate(self.record.items(f"{DATA}/IRS990ScheduleI/RecipientTable"), start=1):
            name = item.get("RecipientBusinessName/BusinessNameLine1Txt")
            grants.append(
                self.grant_row(
                    "990_sched_i",
                    seq,
                    {
                        "recipient_name": name,
                        "recipient_ein": self.value(
                            item, "RecipientEIN", "ein", "recipient_ein", "grant", seq
                        ),
                        **self.recipient_address(item, "", seq),
                        "recipient_irc_section_raw": item.get("IRCSectionDesc"),
                        "cash_amount": self.value(
                            item, "CashGrantAmt", "amount", "cash_amount", "grant", seq
                        ),
                        "non_cash_amount": self.value(
                            item, "NonCashAssistanceAmt", "amount", "non_cash_amount", "grant", seq
                        ),
                        "non_cash_description": item.get("NonCashAssistanceDesc"),
                        "valuation_method": item.get("ValuationMethodUsedDesc"),
                        "purpose": item.get("PurposeOfGrantTxt"),
                        "is_placeholder_recipient": is_placeholder_recipient(name),
                    },
                )
            )
        path = f"{DATA}/IRS990ScheduleI/GrantsOtherAsstToIndivInUSGrp"
        for seq, item in enumerate(self.record.items(path), start=1):
            grants.append(
                self.grant_row(
                    "990_sched_i_individuals",
                    seq,
                    {
                        "assistance_type": item.get("GrantTypeTxt"),
                        "recipient_count": self.value(
                            item, "RecipientCnt", "int", "recipient_count", "grant", seq
                        ),
                        "cash_amount": self.value(
                            item, "CashGrantAmt", "amount", "cash_amount", "grant", seq
                        ),
                        "non_cash_amount": self.value(
                            item, "NonCashAssistanceAmt", "amount", "non_cash_amount", "grant", seq
                        ),
                        "non_cash_description": item.get("NonCashAssistanceDesc"),
                        "valuation_method": item.get("ValuationMethodUsedDesc"),
                        "is_placeholder_recipient": False,
                    },
                )
            )
        path = f"{DATA}/IRS990PF/SupplementaryInformationGrp/GrantOrContributionPdDurYrGrp"
        for seq, item in enumerate(self.record.items(path), start=1):
            name, _ = self.name_of(item, "RecipientBusinessName/BusinessNameLine1Txt", "RecipientPersonNm")
            grants.append(
                self.grant_row(
                    "990pf",
                    seq,
                    {
                        "recipient_name": name,
                        **self.recipient_address(item, "Recipient", seq),
                        "recipient_irc_section_raw": item.get("RecipientFoundationStatusTxt")
                        or item.get("RecipientFoundationStatusCd"),
                        "cash_amount": self.value(item, "Amt", "amount", "cash_amount", "grant", seq),
                        "purpose": item.get("GrantOrContributionPurposeTxt"),
                        "is_placeholder_recipient": is_placeholder_recipient(name),
                    },
                )
            )
        return grants

    def grant_row(self, source: str, seq: int, values: dict) -> dict:
        return {
            **dict.fromkeys(m.GRANT_COLUMNS),
            **values,
            "object_id": self.object_id,
            "source": source,
            "seq": seq,
        }

    def related(self) -> list[dict]:
        rows: list[dict] = []
        for source, group, name_path in m.RELATED_GROUPS:
            for seq, item in enumerate(self.record.items(f"{DATA}/IRS990ScheduleR/{group}"), start=1):
                rows.append(
                    {
                        **dict.fromkeys(m.RELATED_COLUMNS),
                        "object_id": self.object_id,
                        "source": source,
                        "seq": seq,
                        "name": item.get(name_path),
                        "related_ein": self.value(
                            item, "EIN", "ein", "related_ein", "related_organization", seq
                        ),
                        "primary_activity": item.get("PrimaryActivitiesTxt"),
                        "legal_domicile_state": item.get("LegalDomicileStateCd"),
                        "legal_domicile_country": item.get("LegalDomicileForeignCountryCd"),
                        "exempt_code_section_raw": item.get("ExemptCodeSectionTxt"),
                        "is_controlled": self.value(
                            item,
                            "ControlledOrganizationInd",
                            "bool",
                            "is_controlled",
                            "related_organization",
                            seq,
                        ),
                    }
                )
        return rows

    def lines(self) -> list[dict]:
        return (
            self.program_lines()
            + self.program_revenue_lines()
            + self.ubi_lines()
            + self.other_expense_lines()
        )

    def line_row(self, kind: str, seq: int, values: dict) -> dict:
        return {
            **dict.fromkeys(m.LINE_COLUMNS),
            **values,
            "object_id": self.object_id,
            "kind": kind,
            "seq": seq,
        }

    def program_values(
        self, item: Record, seq: int, desc: str, code: str, expense: str, grants: str, revenue: str | None
    ) -> dict | None:
        values = {
            "description": item.get(desc),
            "code": item.get(code),
            "amount": self.value(item, expense, "amount", "amount", "line", seq),
            "grants": self.value(item, grants, "amount", "grants", "line", seq),
            "revenue": self.value(item, revenue, "amount", "revenue", "line", seq) if revenue else None,
        }
        return values if any(v is not None for v in values.values()) else None

    def program_lines(self) -> list[dict]:
        base = f"{DATA}/IRS990"
        items: list[Record] = []
        if self.record.has(base):
            loose = Record(
                {
                    key: self.record.get(f"{base}/{key}")
                    for key in ("Desc", "ActivityCd", "ExpenseAmt", "GrantAmt", "RevenueAmt")
                    if self.record.get(f"{base}/{key}") is not None
                }
            )
            items = [loose]
            items += self.record.items(f"{base}/ProgSrvcAccomActy2Grp")
            items += self.record.items(f"{base}/ProgSrvcAccomActy3Grp")
            items += self.record.items(f"{base}/ProgSrvcAccomActyOtherGrp")
        rows: list[dict] = []
        for item in items:
            values = self.program_values(
                item, len(rows) + 1, "Desc", "ActivityCd", "ExpenseAmt", "GrantAmt", "RevenueAmt"
            )
            if values:
                rows.append(self.line_row("program", len(rows) + 1, values))
        for item in self.record.items(f"{DATA}/IRS990EZ/ProgramSrvcAccomplishmentGrp"):
            values = self.program_values(
                item,
                len(rows) + 1,
                "DescriptionProgramSrvcAccomTxt",
                "ActivityCd",
                "ProgramServiceExpensesAmt",
                "GrantsAndAllocationsAmt",
                None,
            )
            if values:
                rows.append(self.line_row("program", len(rows) + 1, values))
        return rows

    def program_revenue_lines(self) -> list[dict]:
        def values(item: Record, seq: int) -> dict:
            return {
                "amount": self.value(item, "TotalRevenueColumnAmt", "amount", "amount", "line", seq),
                "related_or_exempt": self.value(
                    item, "RelatedOrExemptFuncIncomeAmt", "amount", "related_or_exempt", "line", seq
                ),
                "unrelated_business": self.value(
                    item, "UnrelatedBusinessRevenueAmt", "amount", "unrelated_business", "line", seq
                ),
                "excluded": self.value(item, "ExclusionAmt", "amount", "excluded", "line", seq),
            }

        rows = []
        for seq, item in enumerate(self.record.items(f"{DATA}/IRS990/ProgramServiceRevenueGrp"), start=1):
            rows.append(
                self.line_row(
                    "program_revenue",
                    seq,
                    {
                        "description": item.get("Desc"),
                        "code": item.get("BusinessCd"),
                        "is_all_other": False,
                        **values(item, seq),
                    },
                )
            )
        for item in self.record.items(f"{DATA}/IRS990/TotalOthProgramServiceRevGrp"):
            seq = len(rows) + 1
            rows.append(
                self.line_row(
                    "program_revenue",
                    seq,
                    {
                        "description": "All other program service revenue",
                        "is_all_other": True,
                        **values(item, seq),
                    },
                )
            )
        return rows

    def ubi_lines(self) -> list[dict]:
        rows = []
        for seq, item in enumerate(self.record.items(f"{DATA}/IRS990TScheduleA"), start=1):
            rows.append(
                self.line_row(
                    "ubi_business",
                    seq,
                    {
                        "description": item.get("TradeOrBusinessDesc"),
                        "code": item.get("PrincipalBusinessActivityCd"),
                        "amount": self.value(item, "TotUnrltTrdBusIncmAmt", "amount", "amount", "line", seq),
                        "expenses": self.value(
                            item, "TotUnrltTrdBusIncmExpnssAmt", "amount", "expenses", "line", seq
                        ),
                        "net_income": self.value(
                            item, "TotNetUnrltTrdBusIncmAmt", "amount", "net_income", "line", seq
                        ),
                        "deductions": self.value(
                            item, "TotalDeductionsAmt", "amount", "deductions", "line", seq
                        ),
                        "taxable_income": self.value(
                            item, "UnrelatedBusinessTaxblIncmAmt", "amount", "taxable_income", "line", seq
                        ),
                    },
                )
            )
        return rows

    def other_expense_lines(self) -> list[dict]:
        rows = []
        for seq, item in enumerate(self.record.items(f"{DATA}/IRS990/OtherExpensesGrp"), start=1):
            rows.append(
                self.line_row(
                    "other_expense",
                    seq,
                    {
                        "description": item.get("Desc"),
                        "amount": self.value(item, "TotalAmt", "amount", "amount", "line", seq),
                        "program": self.value(item, "ProgramServicesAmt", "amount", "program", "line", seq),
                        "management": self.value(
                            item, "ManagementAndGeneralAmt", "amount", "management", "line", seq
                        ),
                        "fundraising": self.value(
                            item, "FundraisingAmt", "amount", "fundraising", "line", seq
                        ),
                    },
                )
            )
        return rows


def build_rows(record: Record, object_id: str) -> Rows:
    return Builder(record, object_id).build()
