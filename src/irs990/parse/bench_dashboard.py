from __future__ import annotations

import json
import sys
from pathlib import Path

BAR = "#257de0"
NAMES = {"A": "A · ElementTree", "B": "B · lxml streaming", "C": "C · lxml, all cores"}


def main() -> None:
    from streamlit.web import cli as stcli

    ours, theirs, args = [], [], sys.argv[1:]
    while args:
        flag = args.pop(0)
        target = theirs if flag.startswith("--") and "." in flag else ours
        target.append(flag)
        if target is theirs and "=" not in flag and args and not args[0].startswith("--"):
            target.append(args.pop(0))
    if not any(f.startswith("--server.address") for f in theirs):
        theirs += ["--server.address", "localhost"]
    sys.argv = ["streamlit", "run", str(Path(__file__).resolve()), *theirs, "--", *ours]
    sys.exit(stcli.main())


def table(results: dict) -> list[dict]:
    return [
        {
            "approach": NAMES[a],
            "files": v["files"],
            "MB": round(v["mb"], 1),
            "time (s, median)": round(v["wall_s"], 2),
            "3 runs (s)": ", ".join(f"{t:.2f}" for t in v["all_wall_s"]),
            "files / s": round(v["files_per_s"]),
            "MB / s": round(v["mb_per_s"], 1),
            "CPU time (s)": round(v["cpu_s"], 1),
            "peak memory (MB)": round(v["peak_rss_mb"]),
            "quarantined": v["quarantined"],
        }
        for a, v in results.items()
    ]


def bars(rows: list[dict], field: str, title: str):
    import altair as alt

    data = [{"approach": r["approach"], "value": r[field]} for r in rows]
    base = alt.Chart(alt.Data(values=data)).encode(
        y=alt.Y("approach:N", title=None, sort=None),
        x=alt.X("value:Q", title=title, scale=alt.Scale(domain=[0, max(d["value"] for d in data) * 1.15])),
    )
    marks = base.mark_bar(color=BAR, cornerRadiusEnd=4, height={"band": 0.6})
    labels = base.mark_text(align="left", dx=4, color="#8a8f98").encode(
        text=alt.Text("value:Q", format=",.2~f")
    )
    return (marks + labels).properties(height=150)


def page() -> None:
    import streamlit as st

    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("reports/benchmark.json")
    st.set_page_config(page_title="Parser benchmark", layout="wide")
    st.title("Parser benchmark")
    if not path.exists():
        st.error(f"{path} not found. Run `uv run irs990-bench` first.")
        return
    report = json.loads(path.read_text())
    machine = report["machine"]
    st.caption(f"`{path}` · {machine['cpus']} CPU threads · Python {machine['python']} · median of 3 runs")

    full = report["round_2"]
    fastest = min(full, key=lambda a: full[a]["wall_s"])
    slowest = max(full, key=lambda a: full[a]["wall_s"])
    same = report.get("round_2_identical_rows")
    cols = st.columns(3)
    cols[0].metric(
        "Fastest on all files", NAMES[fastest], help=f"{full[fastest]['wall_s']:.2f} s, median of 3"
    )
    cols[0].caption(f"{full[fastest]['wall_s']:.2f} s for {full[fastest]['files']:,} files")
    cols[1].metric("Speed-up vs slowest", f"{full[slowest]['wall_s'] / full[fastest]['wall_s']:.1f}×")
    cols[2].metric("Same rows from all three", "yes" if same else "NO")

    for key, title, note in [
        ("round_2", "Round 2: all three on all files", "Same input for everyone: the fair race."),
        (
            "round_1",
            "Round 1: each approach on its own group",
            "Groups have the same mix of forms and sizes.",
        ),
    ]:
        st.subheader(title)
        st.caption(note)
        rows = table(report[key])
        left, right = st.columns(2)
        left.altair_chart(
            bars(rows, "time (s, median)", "time, seconds (lower is better)"), use_container_width=True
        )
        right.altair_chart(
            bars(rows, "peak memory (MB)", "peak memory, MB (lower is better)"), use_container_width=True
        )
        st.dataframe(rows, hide_index=True, use_container_width=True)

    st.subheader("Rows produced (round 2)")
    counts = [
        {"approach": NAMES[a], **v["rows"], "checksum (person)": v["checksums"]["person"]}
        for a, v in full.items()
    ]
    st.dataframe(counts, hide_index=True, use_container_width=True)


if __name__ == "__main__":
    page()
