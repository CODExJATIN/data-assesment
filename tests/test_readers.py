from pathlib import Path

import pytest

from irs990.parse.readers import READERS
from irs990.parse.run import parse_files

RETURN = """<?xml version="1.0" encoding="utf-8"?>
<!-- a comment the readers must ignore -->
<Return xmlns="http://www.irs.gov/efile" returnVersion="2024v5.0">
  <ReturnHeader binaryAttachmentCnt="0">
    <ReturnTs>2026-01-13T16:05:03-05:00</ReturnTs>
    <ReturnTypeCd>990</ReturnTypeCd>
    <Filer><EIN>012345678</EIN>
      <BusinessName><BusinessNameLine1Txt>Test Org</BusinessNameLine1Txt></BusinessName></Filer>
  </ReturnHeader>
  <ReturnData documentCnt="1">
    <IRS990 documentId="RetDoc1">
      <Form990PartVIISectionAGrp><PersonNm>First Person</PersonNm><OfficerInd>X</OfficerInd>
      </Form990PartVIISectionAGrp>
      <Form990PartVIISectionAGrp><PersonNm>Second Person</PersonNm></Form990PartVIISectionAGrp>
      <ProgramServiceRevenueGrp/>
      <CYTotalRevenueAmt>  100  </CYTotalRevenueAmt>
    </IRS990>
  </ReturnData>
</Return>
"""


def write(folder: Path, name: str, content: str | bytes) -> Path:
    path = folder / name
    if isinstance(content, str):
        content = content.encode()
    path.write_bytes(content)
    return path


@pytest.mark.parametrize("approach", ["A", "B", "C"])
def test_every_reader_gives_the_same_record(tmp_path, approach):
    path = write(tmp_path, "202600000000000001_public.xml", RETURN)
    values = READERS[approach](path).values
    assert values == READERS["A"](path).values
    assert values["@returnVersion"] == "2024v5.0"
    assert values["ReturnData[0]/@documentCnt"] == "1"
    assert values["ReturnData[0]/IRS990[0]/Form990PartVIISectionAGrp[1]/PersonNm[0]"] == "Second Person"
    assert values["ReturnData[0]/IRS990[0]/CYTotalRevenueAmt[0]"] == "100"
    assert not any("ProgramServiceRevenueGrp" in key for key in values)


@pytest.mark.parametrize("approach", ["A", "B", "C"])
def test_byte_order_mark_is_read(tmp_path, approach):
    path = write(tmp_path, "202600000000000001_public.xml", b"\xef\xbb\xbf" + RETURN.encode())
    assert READERS[approach](path).values == READERS["A"](path).values


@pytest.mark.parametrize("approach", ["A", "B", "C"])
def test_broken_files_are_quarantined_and_the_run_carries_on(tmp_path, approach):
    files = [
        write(tmp_path, "100000000000000001_public.xml", RETURN[:400]),
        write(tmp_path, "100000000000000002_public.xml", ""),
        write(tmp_path, "100000000000000003_public.xml", "<Invoice><Total>5</Total></Invoice>"),
        write(tmp_path, "100000000000000004_public.xml", "this is not xml"),
        write(tmp_path, "not_an_object_id.xml", RETURN),
        write(tmp_path, "202600000000000001_public.xml", RETURN),
    ]
    results = parse_files(files, approach, workers=2)
    assert [result.loaded for result in results] == [False, False, False, False, False, True]
    assert all(result.error for result in results[:5])
    assert results[-1].rows.filing["total_revenue"] == 100
    assert [person["name"] for person in results[-1].rows.person] == ["First Person", "Second Person"]
