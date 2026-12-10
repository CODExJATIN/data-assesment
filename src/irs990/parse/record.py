from __future__ import annotations

import re

POSITION = re.compile(r"\[\d+\]")
NUMBERS = re.compile(r"\[(\d+)\]")


class Record:
    def __init__(self, values: dict[str, str]):
        self.values = values
        self._by_path: dict[str, list[tuple[str, str]]] | None = None

    @property
    def by_path(self) -> dict[str, list[tuple[str, str]]]:
        if self._by_path is None:
            grouped: dict[str, list[tuple[str, str]]] = {}
            for key, value in self.values.items():
                grouped.setdefault(POSITION.sub("", key), []).append((key, value))
            self._by_path = grouped
        return self._by_path

    def get(self, path: str) -> str | None:
        found = self.by_path.get(path)
        return found[0][1] if found else None

    def all(self, path: str) -> list[str]:
        return [value for _, value in self.by_path.get(path, [])]

    def has(self, path: str) -> bool:
        prefix = path + "/"
        return path in self.by_path or any(p.startswith(prefix) for p in self.by_path)

    def items(self, path: str) -> list[Record]:
        depth = path.count("/") + 1
        prefix = path + "/"
        groups: dict[str, dict[str, str]] = {}
        for plain, entries in self.by_path.items():
            if plain != path and not plain.startswith(prefix):
                continue
            for key, value in entries:
                steps = key.split("/")
                groups.setdefault("/".join(steps[:depth]), {})["/".join(steps[depth:])] = value
        ordered = sorted(groups, key=lambda head: [int(n) for n in NUMBERS.findall(head)])
        return [Record(groups[head]) for head in ordered]

    def children(self, path: str) -> list[str]:
        prefix = path + "/"
        seen: dict[str, None] = {}
        for plain in self.by_path:
            if plain.startswith(prefix):
                first = plain[len(prefix) :].split("/", 1)[0]
                if first and not first.startswith("@"):
                    seen.setdefault(first, None)
        return list(seen)
