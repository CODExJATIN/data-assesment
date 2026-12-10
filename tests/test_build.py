import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from irs990.parse.build import NotAReturn, build_rows
from irs990.parse.readers import flatten_tree, read_lxml
from irs990.parse.record import Record


def make(return_type: str, body: str, header: str = "") -> Record:
    xml = f"""<Return xmlns="http://www.irs.gov/efile" returnVersion="2024v5.0">
      <ReturnHeader>
        <ReturnTs>2026-01-13T16:05:03-05:00</ReturnTs>
        <TaxPeriodEndDt>2024-12-31</TaxPeriodEndDt>
        <ReturnTypeCd>{return_type}</ReturnTypeCd>
        <TaxPeriodBeginDt>2024-01-01</TaxPeriodBeginDt>
        <Filer><EIN>012345678</EIN>
          <BusinessName><BusinessNameLine1Txt>Test  Org</BusinessNameLine1Txt></BusinessName>
          <USAddress><CityNm>Buffalo</CityNm><StateAbbreviationCd>NY</StateAbbreviationCd>
          <ZIPCd>142214531</ZIPCd></USAddress></Filer>
        <TaxYr>2024</TaxYr>{header}
      </ReturnHeader>
      <ReturnData documentCnt="2">{body}</ReturnData>
    </Return>"""
    return Record(flatten_tree(ET.fromstring(xml)))


def person(name: str, title: str = "Director") -> str:
    return (
        f"<Form990PartVIISectionAGrp><PersonNm>{name}</PersonNm><TitleTxt>{title}</TitleTxt>"
        "<ReportableCompFromOrgAmt>100</ReportableCompFromOrgAmt><OfficerInd>X</OfficerInd>"
        "</Form990PartVIISectionAGrp>"
    )


def sched_j(name: str, total: int) -> str:
    return (
        f"<RltdOrgOfficerTrstKeyEmplGrp><PersonNm>{name}</PersonNm>"
        f"<TotalCompensationFilingOrgAmt>{total}</TotalCompensationFilingOrgAmt></RltdOrgOfficerTrstKeyEmplGrp>"
    )


def test_filing_columns_are_cleaned():
    rows = build_rows(
        make(
            "990",
            "<IRS990><CYTotalRevenueAmt>345754952</CYTotalRevenueAmt>"
            "<FSAuditedInd>1</FSAuditedInd><AmendedReturnInd>X</AmendedReturnInd></IRS990>",
        ),
        "202600000000000001",
    )
    filing = rows.filing
    assert filing["ein"] == "012345678"
    assert filing["total_revenue"] == 345_754_952
    assert filing["financials_audited"] is True
    assert filing["is_amended"] is True
    assert (filing["zip5"], filing["zip4"]) == ("14221", "4531")
    assert filing["name_normalized"] == "TEST ORG"
    assert filing["period_days"] == 366
    assert filing["documents"] == ["IRS990"]
    assert filing["document_count"] == 2


def test_missing_answer_stays_null():
    rows = build_rows(make("990", "<IRS990><FSAuditedInd>0</FSAuditedInd></IRS990>"), "1")
    assert rows.filing["financials_audited"] is False
    assert rows.filing["lobbying"] is None


def test_a_value_that_cannot_be_cleaned_becomes_null_and_is_flagged():
    rows = build_rows(make("990", "<IRS990><CYTotalRevenueAmt>12.50</CYTotalRevenueAmt></IRS990>"), "1")
    assert rows.filing["total_revenue"] is None
    assert [issue.rule for issue in rows.issues] == ["value_not_converted"]


def test_schedule_j_joins_exact_name_first_then_cleaned_name():
    body = (
        "<IRS990>"
        + person("LLOYD KITCHEN III", "President")
        + person("LLOYD KITCHEN", "EVP")
        + person("Gerald Macdonald")
        + "</IRS990>"
        + "<IRS990ScheduleJ>"
        + sched_j("LLOYD KITCHEN III", 10)
        + sched_j("Gerald Macdonald PhD", 20)
        + sched_j("Thomas Blacklock", 30)
        + "</IRS990ScheduleJ>"
    )
    rows = build_rows(make("990", body), "1")
    by_name = {p["name"]: p for p in rows.person if p["source"] == "990_part_vii"}
    assert by_name["LLOYD KITCHEN III"]["sj_total_comp"] == 10
    assert by_name["LLOYD KITCHEN"]["sj_total_comp"] is None
    assert by_name["Gerald Macdonald"]["sj_name"] == "Gerald Macdonald PhD"
    unmatched = [p for p in rows.person if p["source"] == "sched_j"]
    assert [(p["sj_name"], p["seq"], p["name"]) for p in unmatched] == [("Thomas Blacklock", 1, None)]
    assert [issue.rule for issue in rows.issues] == ["schedule_j_name_not_in_part_vii"]


def test_repeated_names_pair_in_list_order():
    body = (
        "<IRS990>"
        + person("Elizabeth Matthews")
        + person("Elizabeth Matthews")
        + "</IRS990>"
        + "<IRS990ScheduleJ>"
        + sched_j("Elizabeth Matthews", 1)
        + sched_j("Elizabeth Matthews", 2)
        + "</IRS990ScheduleJ>"
    )
    rows = build_rows(make("990", body), "1")
    assert [p["sj_total_comp"] for p in rows.person] == [1, 2]


def ez(assets: int, net_assets: int, liabilities: str = "") -> Record:
    return make(
        "990EZ",
        f"<IRS990EZ><Form990TotalAssetsGrp><EOYAmt>{assets}</EOYAmt></Form990TotalAssetsGrp>"
        f"{liabilities}<NetAssetsOrFundBalancesGrp><EOYAmt>{net_assets}</EOYAmt>"
        "</NetAssetsOrFundBalancesGrp></IRS990EZ>",
    )


def test_blank_ez_liabilities_become_zero_when_the_balance_sheet_balances():
    rows = build_rows(ez(94104, 94104), "1")
    assert rows.filing["total_liabilities_eoy"] == 0
    assert rows.filing["liabilities_derived"] is True


def test_blank_ez_liabilities_stay_null_and_are_flagged_when_it_does_not_balance():
    rows = build_rows(ez(0, 28809), "1")
    assert rows.filing["total_liabilities_eoy"] is None
    assert rows.filing["liabilities_derived"] is False
    assert [issue.rule for issue in rows.issues] == ["ez_liabilities_blank_balance_off"]


def test_reported_ez_liabilities_are_kept():
    rows = build_rows(
        ez(100, 60, "<SumOfTotalLiabilitiesGrp><EOYAmt>40</EOYAmt></SumOfTotalLiabilitiesGrp>"), "1"
    )
    assert rows.filing["total_liabilities_eoy"] == 40
    assert rows.filing["liabilities_derived"] is False


def test_empty_list_items_are_skipped():
    body = (
        "<IRS990><ProgramServiceRevenueGrp/><ProgramServiceRevenueGrp><Desc>Title XX Fees</Desc>"
        "<TotalRevenueColumnAmt>1309462</TotalRevenueColumnAmt></ProgramServiceRevenueGrp>"
        "<TotalOthProgramServiceRevGrp><TotalRevenueColumnAmt>5</TotalRevenueColumnAmt>"
        "</TotalOthProgramServiceRevGrp></IRS990>"
    )
    lines = [line for line in build_rows(make("990", body), "1").line if line["kind"] == "program_revenue"]
    assert [(line["seq"], line["description"], line["amount"], line["is_all_other"]) for line in lines] == [
        (1, "Title XX Fees", 1309462, False),
        (2, "All other program service revenue", 5, True),
    ]


def test_placeholder_highest_paid_name_is_skipped():
    body = (
        "<IRS990EZ><CompensationHighestPaidEmplGrp><PersonNm>NONE</PersonNm><CompensationAmt>0</CompensationAmt>"
        "</CompensationHighestPaidEmplGrp><CompensationHighestPaidEmplGrp><PersonNm>Amy Corbett</PersonNm>"
        "<CompensationAmt>2499</CompensationAmt></CompensationHighestPaidEmplGrp></IRS990EZ>"
    )
    people = build_rows(make("990EZ", body), "1").person
    assert [(p["seq"], p["name"], p["comp_from_org"]) for p in people] == [(1, "Amy Corbett", 2499)]


def test_grants_to_individuals_have_no_recipient_name():
    body = (
        "<IRS990ScheduleI><GrantsOtherAsstToIndivInUSGrp><GrantTypeTxt>SCHOLARSHIPS</GrantTypeTxt>"
        "<RecipientCnt>15</RecipientCnt><CashGrantAmt>30500</CashGrantAmt></GrantsOtherAsstToIndivInUSGrp>"
        "</IRS990ScheduleI>"
    )
    grant = build_rows(make("990", body), "1").grant[0]
    assert (
        grant["source"],
        grant["assistance_type"],
        grant["recipient_count"],
        grant["cash_amount"],
        grant["recipient_name"],
    ) == ("990_sched_i_individuals", "SCHOLARSHIPS", 15, 30500, None)


def test_file_without_a_return_type_is_rejected():
    record = Record(flatten_tree(ET.fromstring("<Something><Else>1</Else></Something>")))
    with pytest.raises(NotAReturn):
        build_rows(record, "1")


def test_foreign_filer_keeps_city_street_and_country():
    oid = "202600139349301050"
    filing = build_rows(read_lxml(Path(f"data/{oid}_public.xml")), oid).filing
    assert (filing["address_line1"], filing["city"], filing["province"]) == (
        "PO BOX 67484",
        "ATHENS",
        "PALLINI",
    )
    assert (filing["state"], filing["country"], filing["foreign_postal_code"]) == (None, "GR", "15302")


def test_us_filer_gets_country_us():
    oid = "202503609349200600"
    filing = build_rows(read_lxml(Path(f"data/{oid}_public.xml")), oid).filing
    assert (filing["state"], filing["country"]) == ("PA", "US")
    assert filing["website"] == "nawbo.org/philadelphia"
    assert filing["website_raw"] == "www.nawbo.org/philadelphia"


def test_placeholder_website_is_null_but_kept_raw():
    oid = "202503609349200200"
    filing = build_rows(read_lxml(Path(f"data/{oid}_public.xml")), oid).filing
    assert filing["website"] is None and filing["website_raw"] == "www."


def test_foreign_grant_recipient_province_is_not_a_state():
    oid = "202600099349100050"
    grant = build_rows(read_lxml(Path(f"data/{oid}_public.xml")), oid).grant[0]
    assert (grant["recipient_city"], grant["recipient_province"]) == ("OGBA", "LAGOS")
    assert (grant["recipient_state"], grant["recipient_country"]) == (None, "NI")
