from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from lxml import etree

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


def read_lxml(path: Path) -> Record:
    return Record(flatten_tree(etree.parse(str(path)).getroot()))


def read_lxml_stream(path: Path) -> Record:
    values: dict[str, str] = {}
    paths: list[str] = []
    counts: list[dict[str, int]] = [{}]
    has_children: list[bool] = []
    for event, element in etree.iterparse(str(path), events=("start", "end")):
        if event == "start":
            if has_children:
                has_children[-1] = True
            if not paths and not has_children:
                for name, value in element.attrib.items():
                    values[f"@{local(name)}"] = value
                paths.append("")
            else:
                tag = local(element.tag)
                siblings = counts[-1]
                position = siblings.get(tag, 0)
                siblings[tag] = position + 1
                parent = paths[-1]
                own = f"{parent}/{tag}[{position}]" if parent else f"{tag}[{position}]"
                for name, value in element.attrib.items():
                    values[f"{own}/@{local(name)}"] = value
                paths.append(own)
            counts.append({})
            has_children.append(False)
            continue
        own = paths.pop()
        counts.pop()
        leaf = not has_children.pop()
        if leaf and own and element.text is not None and element.text.strip():
            values[own] = element.text.strip()
        element.clear()
        if paths:
            parent = element.getparent()
            while parent is not None and element.getprevious() is not None:
                del parent[0]
    return Record(values)


READERS = {"A": read_elementtree, "B": read_lxml_stream, "C": read_lxml}
