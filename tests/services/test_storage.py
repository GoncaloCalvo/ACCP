"""Tests for StorageService (MDD Section 5.5). Uses pytest's tmp_path — no Docker."""
import uuid
from pathlib import Path

import pytest

from app.services.storage_service import FALLBACK_FILENAME, StorageService


@pytest.fixture
def svc(tmp_path: Path, monkeypatch) -> StorageService:
    monkeypatch.setattr(
        "app.services.storage_service.settings.UPLOAD_BASE_DIR", str(tmp_path / "uploads")
    )
    return StorageService()


def _save(svc: StorageService, data: bytes, version: int, name: str = "draft.txt") -> Path:
    return Path(svc.save(data, uuid.UUID(int=1), uuid.UUID(int=2), version, name))


def test_save_round_trips_through_read(svc: StorageService):
    path = _save(svc, b"chapter one", 1)
    assert svc.read(str(path)) == b"chapter one"


def test_versions_with_the_same_filename_do_not_overwrite_each_other(svc: StorageService):
    """The defect v1.6.0 fixed: no version segment meant v2 replaced v1's bytes."""
    v1 = _save(svc, b"first draft", 1)
    v2 = _save(svc, b"second draft", 2)
    assert v1 != v2
    assert svc.read(str(v1)) == b"first draft"
    assert svc.read(str(v2)) == b"second draft"


def test_path_is_project_document_version_filename(svc: StorageService):
    path = _save(svc, b"x", 3)
    assert path.parts[-4:] == (str(uuid.UUID(int=1)), str(uuid.UUID(int=2)), "v3", "draft.txt")


def test_traversal_in_filename_is_stripped(svc: StorageService):
    path = _save(svc, b"x", 1, name="../../../etc/passwd")
    assert path.name == "passwd"
    assert path.resolve().is_relative_to(svc._base)


@pytest.mark.parametrize("name", [".", "..", "...", ""])
def test_names_that_sanitize_to_nothing_fall_back(svc: StorageService, name: str):
    """'..' would otherwise address the document directory's parent."""
    path = _save(svc, b"x", 1, name=name)
    assert path.name == FALLBACK_FILENAME
    assert path.is_file()


def test_unsafe_characters_are_replaced(svc: StorageService):
    assert _save(svc, b"x", 1, name="my draft (final).txt").name == "my_draft__final_.txt"


def test_no_tmp_file_left_behind(svc: StorageService):
    path = _save(svc, b"x", 1)
    assert [p.name for p in path.parent.iterdir()] == ["draft.txt"]


def test_read_rejects_sibling_dir_sharing_the_base_prefix(svc: StorageService):
    """A string startswith() check accepted '/data/uploads-evil' for base '/data/uploads'."""
    evil = svc._base.parent / (svc._base.name + "-evil") / "secret.txt"
    evil.parent.mkdir(parents=True)
    evil.write_bytes(b"not yours")
    with pytest.raises(PermissionError):
        svc.read(str(evil))


def test_read_rejects_dotdot_escape(svc: StorageService):
    _save(svc, b"x", 1)
    with pytest.raises(PermissionError):
        svc.read(str(svc._base / ".." / "outside.txt"))
