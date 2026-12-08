from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from irs990.explore.report import block_markdown

BAR = "#257de0"


def main() -> None:
    from streamlit.web import cli as stcli

    ours, theirs, args = [], [], sys.argv[1:]
    while args:
        flag = args.pop(0)
        target = theirs if flag.startswith("--") and "." in flag.split("=")[0] else ours
        target.append(flag)
        if "=" not in flag and args and not args[0].startswith("--"):
            target.append(args.pop(0))
    if not any(f.startswith("--server.address") for f in theirs):
        theirs += ["--server.address", "localhost"]
    sys.argv = ["streamlit", "run", str(Path(__file__).resolve()), *theirs, "--", *ours]
    sys.exit(stcli.main())


def _chart(block: dict) -> None:
    import altair as alt
    import pandas as pd
    import streamlit as st

    label, value = block["headers"][0], block["headers"][1]
    df = pd.DataFrame([{label: r[0], value: int(r[1].replace(",", "")),
                        "%": r[2] if len(r) > 2 else ""} for r in block["rows"]])
    chart = (
        alt.Chart(df)
        .mark_bar(color=BAR, cornerRadiusEnd=4)
        .encode(
            x=alt.X(f"{value}:Q", title=value),
            y=alt.Y(f"{label}:N", sort="-x", title=None, axis=alt.Axis(labelLimit=420)),
            tooltip=[alt.Tooltip(f"{label}:N"), alt.Tooltip(f"{value}:Q", format=","),
                     alt.Tooltip("%:N")],
        )
        .properties(height=alt.Step(24))
    )
    st.altair_chart(chart, width="stretch")


def _draw(block: dict) -> None:
    import streamlit as st

    md = block_markdown(block)
    if block["type"] == "table":
        st.markdown(md, unsafe_allow_html="<br>" in md)
        if block.get("chart"):
            with st.expander("show as chart"):
                _chart(block)
    else:
        st.markdown(md)


def _sections(blocks: list[dict]) -> tuple[list[dict], dict[str, list[dict]]]:
    intro: list[dict] = []
    sections: dict[str, list[dict]] = {}
    current = None
    for b in blocks:
        if b["type"] == "heading" and b["level"] == 2:
            current = b["text"]
            sections[current] = [b]
        elif current is None:
            intro.append(b)
        else:
            sections[current].append(b)
    return intro, sections


def app() -> None:
    import streamlit as st

    parser = argparse.ArgumentParser()
    parser.add_argument("--reports", type=Path, default=Path("reports"))
    args, _ = parser.parse_known_args()

    st.set_page_config(page_title="IRS 990 batch findings", layout="wide")
    path = args.reports / "summary.json"
    if not path.exists():
        st.error(f"No summary.json in `{args.reports}`. Run `uv run irs990-explore` first.")
        st.stop()
    intro, sections = _sections(json.loads(path.read_text())["blocks"])

    for b in intro:
        _draw(b)
    choice = st.sidebar.radio("Section", ["All sections", *sections])
    for title, blocks in sections.items():
        if choice in ("All sections", title):
            for b in blocks:
                _draw(b)


if __name__ == "__main__":
    app()
