from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from app.core.exceptions import NotFound, PayloadTooLarge, Unprocessable
from app.integrations.file_storage import LocalFileStorage


async def _chunks(*parts: bytes) -> AsyncIterator[bytes]:
    for part in parts:
        yield part


def _files(root: Path) -> list[Path]:
    return [path for path in root.rglob("*") if path.is_file()]


async def test_save_writes_file_inside_subdir(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path, max_bytes=100)

    stored = await storage.save(_chunks(b"hello ", b"world"), subdir="works", original_name="a.pdf")

    assert stored.size == 11
    assert stored.path.startswith("works/")
    assert stored.path.endswith(".pdf")
    assert storage.resolve(stored.path).read_bytes() == b"hello world"


async def test_original_name_cannot_escape_base_dir(tmp_path: Path) -> None:
    base = tmp_path / "uploads"
    storage = LocalFileStorage(base, max_bytes=100)

    stored = await storage.save(_chunks(b"x"), subdir="works", original_name="../../evil.sh")

    assert storage.resolve(stored.path).is_relative_to(base.resolve())
    assert _files(tmp_path) == [storage.resolve(stored.path)]
    assert "evil" not in stored.path


async def test_too_large_upload_is_rejected_and_leaves_nothing(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path, max_bytes=10)

    with pytest.raises(PayloadTooLarge):
        await storage.save(_chunks(b"123456", b"7890A"), subdir="works", original_name="big.bin")

    assert _files(tmp_path) == []


async def test_empty_upload_is_rejected_and_leaves_nothing(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path, max_bytes=10)

    with pytest.raises(Unprocessable):
        await storage.save(_chunks(), subdir="works", original_name="empty.txt")

    assert _files(tmp_path) == []


@pytest.mark.parametrize("path", ["../secret.txt", "works/../../secret.txt", "works/missing.pdf"])
async def test_resolve_refuses_outside_or_missing_paths(tmp_path: Path, path: str) -> None:
    (tmp_path / "secret.txt").write_text("secret")
    storage = LocalFileStorage(tmp_path / "uploads", max_bytes=10)

    with pytest.raises(NotFound):
        storage.resolve(path)


async def test_delete_removes_file_and_tolerates_missing(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path, max_bytes=10)
    stored = await storage.save(_chunks(b"x"), subdir="works", original_name="a.txt")

    storage.delete(stored.path)
    storage.delete(stored.path)

    assert _files(tmp_path) == []
