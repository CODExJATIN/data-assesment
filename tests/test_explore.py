import json
from pathlib import Path

import pytest

from irs990.explore.census import PathCensusCollector, value_type
from irs990.explore.cli import main
from irs990.explore.inventory import InventoryCollector
from irs990.explore.quality import QualityCollector
from irs990.explore.report import to_markdown
from irs990.explore.scan import scan
from irs990.xml_reader import find_text, read_return

FIXTURES = Path(__file__).parent / "fixtures"
FULL_990 = FIXTURES / "202600000000000001_public.xml"
EZ = FIXTURES / "202600000000000002_public.xml"
TRUNCATED = FIXTURES / "202600000000000003_public.xml"
EMPTY = FIXTURES / "202600000000000004_public.xml"
NOT_A_RETURN = FIXTURES / "not_a_return.xml"


def test_reads_file_with_bom_and_extracts_object_id():
    rf = read_return(FULL_990)
    assert rf.ok and rf.has_bom
    assert rf.object_id == "202600000000000001"


def test_filer_ein_is_read_by_full_path_not_preparer_ein():
    rf = read_return(FULL_990)
    assert find_text(rf.root, "ReturnHeader/Filer/EIN") == "012345678"


@pytest.mark.parametrize("path, message", [
    (TRUNCATED, "parse error"),
    (EMPTY, "parse error"),
    (NOT_A_RETURN, "unexpected root element"),
])
def test_bad_files_are_reported_not_raised(path, message):
    rf = read_return(path)
    assert not rf.ok
    assert message in rf.error


def test_non_matching_filename_has_no_object_id():
    assert read_return(NOT_A_RETURN).object_id is None


@pytest.fixture(scope="module")
def collectors():
    inv, census, quality = InventoryCollector(), PathCensusCollector(), QualityCollector()
    count = scan(FIXTURES, [inv, census, quality], progress_every=0)
    return count, inv, census, quality


def test_scan_continues_past_broken_files(collectors):
    count, inv, _, _ = collectors
    assert count == 5
    assert len(inv.summary()["parse_errors"]) == 3


def test_inventory_header_fields(collectors):
    _, inv, _, _ = collectors
    rec = next(r for r in inv.records if r["file"] == FULL_990.name)
    assert rec["return_type"] == "990"
    assert rec["ein"] == "012345678"
    assert rec["state"] == "NJ"
    assert rec["documents"] == "IRS990|IRS990ScheduleB"
    assert rec["document_count_attr"] == "2"


def test_amended_flag_found_even_with_attribute(collectors):
    _, inv, _, _ = collectors
    amended = {r["file"]: r["amended"] for r in inv.records if not r["error"]}
    assert amended == {FULL_990.name: True, EZ.name: False}


def test_inventory_summary(collectors):
    _, inv, _, _ = collectors
    s = inv.summary()
    assert s["return_type"] == {"990": 1, "990EZ": 1}
    assert s["distinct_ein"] == 2
    assert s["document_count_mismatch"] == 0
    assert s["schema_year_eq_tax_year"] == 2


def test_value_types():
    assert [value_type(v) for v in ("X", "12", "-3", "1.50", "2024-01-31", "abc")] == [
        "bool", "int", "int", "decimal", "date", "text"]


def test_census_detects_repeating_group(collectors):
    _, _, census, _ = collectors
    groups = {g["path"]: g for g in census.repeating_groups()}
    officers = groups["Return/ReturnData/IRS990/Form990PartVIISectionAGrp"]
    assert officers["rows"] == 3 and officers["max_per_file"] == 3


def test_census_counts_files_per_path(collectors):
    _, _, census, _ = collectors
    assert census.stats["Return/ReturnHeader/Filer/EIN"].files == 2
    assert census.stats["Return/ReturnData/IRS990/CYTotalRevenueAmt"].by_type == {"990": 1}


def test_find_concept_by_relative_path(collectors):
    _, _, census, _ = collectors
    hits = census.find("990EZ", r"Form990TotalAssetsGrp/EOYAmt")
    assert hits == [("Return/ReturnData/IRS990EZ/Form990TotalAssetsGrp/EOYAmt", 1.0)]


def test_quality_profiles(collectors):
    _, _, _, quality = collectors
    q = quality.summary()
    assert q["bool_spellings"] == {"X": 1, "true": 1, "1": 1}
    assert q["non_numeric_amounts"] == {("TotalContributionsAmt", "RESTRICTED"): 1}
    assert q["zip_formats"] == {"5 digits": 1, "9 digits": 1}
    assert q["zip_leading_zero"] == 1
    assert q["website"] == {"placeholder": 1}
    assert q["schedule_promises"] == {("IRS990ScheduleB", "attached"): 1,
                                      ("IRS990ScheduleC", "missing"): 1}
    assert q["unmatched_references"] == {}
    assert q["officer_institution_rows"] == 1


def test_consistency_checks(collectors):
    _, _, _, quality = collectors
    checks = {name: (compared, failed) for name, _, compared, failed, _ in
              quality.summary()["checks"]}
    assert checks["revenue - expenses = reported difference"] == (1, 0)
    assert checks["assets - liabilities = net assets (EOY)"] == (1, 1)
    assert checks["revenue - expenses = excess/deficit"] == (1, 0)


def test_cli_writes_all_outputs(tmp_path):
    main(["--data", str(FIXTURES), "--out", str(tmp_path), "--batch", "fixtures"])
    for name in ("findings.md", "summary.json", "inventory.csv", "path_census.csv",
                 "path_by_type_version.csv"):
        assert (tmp_path / name).stat().st_size > 0
    report = (tmp_path / "findings.md").read_text()
    assert "# Findings – batch `fixtures`" in report
    assert "parse errors | 3" in report
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["batch"] == "fixtures"
    assert to_markdown(summary["blocks"]) == report
