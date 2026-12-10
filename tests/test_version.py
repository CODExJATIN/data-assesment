import shutil
from pathlib import Path

from irs990.load.version import PACKAGE, VERSIONED, file_hash, parser_version, plan

HASHES = {"a_public.xml": "h1", "b_public.xml": "h2", "c_public.xml": "h3"}


def test_unchanged_files_are_skipped():
    loaded = {"a_public.xml": ("h1", "v1"), "b_public.xml": ("h2", "v1"), "c_public.xml": ("h3", "v1")}
    assert plan(HASHES, loaded, "v1") == ([], ["a_public.xml", "b_public.xml", "c_public.xml"])


def test_new_and_changed_files_are_loaded():
    loaded = {"a_public.xml": ("h1", "v1"), "b_public.xml": ("OLD", "v1")}
    todo, skipped = plan(HASHES, loaded, "v1")
    assert todo == ["b_public.xml", "c_public.xml"]
    assert skipped == ["a_public.xml"]


def test_a_new_parser_version_reloads_everything():
    loaded = {name: (digest, "v1") for name, digest in HASHES.items()}
    assert plan(HASHES, loaded, "v2") == (list(HASHES), [])


def test_force_reloads_everything():
    loaded = {name: (digest, "v1") for name, digest in HASHES.items()}
    assert plan(HASHES, loaded, "v1", force=True) == (list(HASHES), [])


def test_file_hash_changes_when_one_byte_changes(tmp_path):
    path = tmp_path / "x_public.xml"
    path.write_bytes(b"<Return>1</Return>")
    first = file_hash(path)
    path.write_bytes(b"<Return>2</Return>")
    assert file_hash(path) != first
    assert len(first) == 64


def test_parser_version_changes_when_the_mapping_changes(tmp_path):
    for name in VERSIONED:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(PACKAGE / name, tmp_path / name)
    before = parser_version(tmp_path)
    assert before == parser_version(PACKAGE)
    mapping = tmp_path / "parse/mapping.py"
    mapping.write_text(mapping.read_text() + "\n# changed\n")
    assert parser_version(tmp_path) != before


def test_versioned_files_exist():
    assert all((PACKAGE / name).exists() for name in VERSIONED)
    assert isinstance(Path(PACKAGE), Path)
