from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from irs990.parse.record import Record

NAMESPACE = "{http://www.irs.gov/efile}"


def local(tag: str) -> str:
    return tag[len(NAMESPACE) :] if tag.startswith(NAMESPACE) else tag.rsplit("}", 1)[-1]


def has_child_elements(element) -> bool:
    return any(isinstance(child.tag, str) for child in element)


def flatten_tree(root) -> dict[str, str]:
    values: dict[str, str] = {}
    for name, value in root.attrib.items():
        values[f"@{local(name)}"] = value

    def walk(element, path: str) -> None:
        counts: dict[str, int] = {}
        for child in element:
            if not isinstance(child.tag, str):
                continue
            tag = local(child.tag)
            position = counts.get(tag, 0)
            counts[tag] = position + 1
            child_path = f"{path}/{tag}[{position}]" if path else f"{tag}[{position}]"
            for name, value in child.attrib.items():
                values[f"{child_path}/@{local(name)}"] = value
            if has_child_elements(child):
                walk(child, child_path)
            elif child.text is not None and child.text.strip():
                values[child_path] = child.text.strip()

    walk(root, "")
    return values


def read_elementtree(path: Path) -> Record:
    return Record(flatten_tree(ET.parse(path).getroot()))

