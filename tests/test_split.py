from irs990.parse.split import assign_groups, size_band


def rows(n, return_type="990", size=1000):
    return [
        {"file": f"{i:018d}_public.xml", "return_type": return_type, "size_bytes": str(size + i)}
        for i in range(n)
    ]


def test_every_file_gets_exactly_one_group():
    assigned = assign_groups(rows(10))
    assert len(assigned) == 10
    assert {r["group"] for r in assigned} == {"A", "B", "C"}


def test_each_form_type_is_shared_evenly():
    assigned = assign_groups(rows(9, "990") + rows(6, "990EZ"))
    for form in ("990", "990EZ"):
        counts = [sum(1 for r in assigned if r["return_type"] == form and r["group"] == g) for g in "ABC"]
        assert max(counts) - min(counts) <= 1


def test_split_is_the_same_every_run():
    data = rows(30)
    assert assign_groups(data) == assign_groups(list(reversed(data)))


def test_unreadable_files_still_get_a_group():
    assigned = assign_groups([{"file": "x.xml", "return_type": "", "size_bytes": "0"}])
    assert assigned[0]["group"] == "A"


def test_size_bands():
    assert size_band(19_999) == "under 20 KB"
    assert size_band(20_000) == "20-50 KB"
    assert size_band(2_000_000) == "150 KB and over"
