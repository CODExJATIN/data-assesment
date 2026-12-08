from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

EFILE_NS = "http://www.irs.gov/efile"
_PREFIX = f"{{{EFILE_NS}}}"
_BOM = b"\xef\xbb\xbf"
_FILENAME_RE = re.compile(r"^(\d{18})_public\.xml$")
TRUE_VALUES = frozenset({"X", "true", "1"})


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def qualify(path: str) -> str:
    return "/".join(p if p in (".", "..", "*", "") else _PREFIX + p for p in path.split("/"))


def find_text(element: ET.Element, path: str) -> str | None:
    found = element.find(qualify(path))
    if found is None or found.text is None:
        return None
    return found.text.strip() or None


def iter_tag(element: ET.Element, name: str) -> Iterator[ET.Element]:
    return element.iter(_PREFIX + name)


@dataclass(frozen=True)
class ReturnFile:
    path: Path
    size_bytes: int
    has_bom: bool
    root: ET.Element | None
    error: str | None

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def object_id(self) -> str | None:
        match = _FILENAME_RE.match(self.path.name)
        return match.group(1) if match else None

    @property
    def ok(self) -> bool:
        return self.root is not None


def read_return(path: Path) -> ReturnFile:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return ReturnFile(path, 0, False, None, f"read error: {exc}")
    has_bom = raw.startswith(_BOM)
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        return ReturnFile(path, len(raw), has_bom, None, f"parse error: {exc}")
    if root.tag != _PREFIX + "Return":
        return ReturnFile(path, len(raw), has_bom, None, f"unexpected root element: {root.tag}")
    return ReturnFile(path, len(raw), has_bom, root, None)


def iter_return_files(data_dir: Path) -> Iterator[ReturnFile]:
    for path in sorted(data_dir.glob("*.xml")):
        yield read_return(path)
