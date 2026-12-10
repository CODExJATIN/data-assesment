from __future__ import annotations

import hashlib
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent
VERSIONED = [
    "parse/record.py",
    "parse/readers.py",
    "parse/clean.py",
    "parse/mapping.py",
    "parse/build.py",
    "parse/run.py",
    "load/schema.py",
    "load/load.py",
    "load/rules.py",
]


def parser_version(root: Path = PACKAGE) -> str:
    digest = hashlib.sha256()
    for name in VERSIONED:
        digest.update(name.encode())
        digest.update((root / name).read_bytes())
    return digest.hexdigest()[:12]


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def plan(
    hashes: dict[str, str], loaded: dict[str, tuple[str, str]], version: str, force: bool = False
) -> tuple[list[str], list[str]]:
    todo, skipped = [], []
    for name, digest in hashes.items():
        if not force and loaded.get(name) == (digest, version):
            skipped.append(name)
        else:
            todo.append(name)
    return todo, skipped
