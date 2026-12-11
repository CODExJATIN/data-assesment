from irs990.parse.bench import ROUND_2_ORDERS, summarize


def run(wall: float, cpu: float = 1.0, checksum: str = "x") -> dict:
    return {
        "approach": "A",
        "files": 100,
        "mb": 10.0,
        "quarantined": 0,
        "rows": {"filing": 100},
        "checksums": {"filing": checksum},
        "wall_s": wall,
        "cpu_s": cpu,
        "peak_rss_mb": 50.0,
    }


def test_median_ignores_one_slow_run():
    summary = summarize([run(8.2), run(11.9), run(8.3)])
    assert summary["wall_s"] == 8.3
    assert summary["files_per_s"] == 100 / 8.3
    assert summary["same_rows_every_run"]


def test_different_rows_between_runs_are_reported():
    runs = [run(1, checksum="x"), run(1, checksum="y"), run(1, checksum="x")]
    assert not summarize(runs)["same_rows_every_run"]


def test_every_approach_takes_each_position_once_in_round_2():
    for position in range(3):
        assert sorted(order[position] for order in ROUND_2_ORDERS) == ["A", "B", "C"]


def test_the_checksum_covers_every_table_the_parser_makes():
    from irs990.parse.bench import TABLES
    from irs990.parse.build import Rows

    assert set(TABLES) == set(Rows(filing={}).tables())
