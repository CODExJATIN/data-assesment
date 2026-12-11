import json
from pathlib import Path

from irs990.load.load import staged_select, staging_sql
from irs990.parse.build import build_rows, to_json
from irs990.parse.readers import read_elementtree, read_lxml, read_lxml_stream

EXAMPLE = "202503609349200300"


def rows(reader=read_lxml):
    return build_rows(reader(Path(f"data/{EXAMPLE}_public.xml")), EXAMPLE).leftout_document


def test_a_repeated_tag_becomes_a_list_and_a_single_one_stays_a_value():
    values = {
        "Detail[0]/Reference[0]": "Part I, line 10",
        "Detail[1]/Reference[0]": "Part I, line 16",
        "Note[0]": "one",
    }
    assert to_json(values) == {
        "Detail": [{"Reference": "Part I, line 10"}, {"Reference": "Part I, line 16"}],
        "Note": "one",
    }


def test_attributes_and_text_on_the_same_tag_are_both_kept():
    assert to_json({"Ind[0]": "X", "Ind[0]/@referenceDocumentId": "IRS990ScheduleO"}) == {
        "Ind": {"@referenceDocumentId": "IRS990ScheduleO", "#text": "X"}
    }


def test_only_documents_we_do_not_extract_are_kept_as_json():
    found = [(r["document_name"], r["seq"]) for r in rows()]
    assert found == [("IRS990ScheduleB", 1), ("IRS990ScheduleO", 1)]


def test_schedule_o_keeps_every_explanation_line():
    schedule_o = json.loads(rows()[1]["content"])
    references = [d["FormAndLineReferenceDesc"] for d in schedule_o["SupplementalInformationDetail"]]
    assert references[:2] == ["Part I, line 10", "Part I, line 16"]


def test_every_reader_gives_the_same_json():
    assert rows(read_elementtree) == rows(read_lxml) == rows(read_lxml_stream)


def test_json_is_staged_as_text_and_parsed_on_insert():
    assert "CONTENT VARCHAR" in staging_sql("LEFTOUT_DOCUMENT")
    assert "PARSE_JSON(CONTENT)" in staged_select("LEFTOUT_DOCUMENT")
