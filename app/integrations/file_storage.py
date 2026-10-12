import re
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path

from app.core.exceptions import NotFound, PayloadTooLarge, Unprocessable

_SAFE_EXTENSION = re.compile(r"^\.[A-Za-z0-9]{1,10}$")


@dataclass(frozen=True, slots=True)
class StoredFile:
    path: str  # относительный путь внутри хранилища, с прямыми слэшами
    size: int


class LocalFileStorage:
    """Файлы на локальном диске. Имя на диске — случайное; исходное имя хранит вызывающий."""

    def __init__(self, base_dir: Path, *, max_bytes: int) -> None:
        self._base_dir = base_dir.resolve()
        self._max_bytes = max_bytes

    async def save(
        self, chunks: AsyncIterator[bytes], *, subdir: str, original_name: str
    ) -> StoredFile:
        extension = Path(original_name).suffix
        if not _SAFE_EXTENSION.match(extension):
            extension = ""
        relative = f"{subdir}/{uuid.uuid4().hex}{extension.lower()}"
        target = self._base_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)

        size = 0
        try:
            with target.open("wb") as file:
                async for chunk in chunks:
                    size += len(chunk)
                    if size > self._max_bytes:
                        limit_mb = self._max_bytes / (1024 * 1024)
                        raise PayloadTooLarge(f"Файл больше допустимого размера ({limit_mb:g} МБ)")
                    file.write(chunk)
            if size == 0:
                raise Unprocessable("Файл пустой")
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        return StoredFile(path=relative, size=size)

    def resolve(self, path: str) -> Path:
        """Абсолютный путь к файлу. Всё, что вне хранилища или отсутствует, — NotFound."""
        target = (self._base_dir / path).resolve()
        if not target.is_relative_to(self._base_dir) or not target.is_file():
            raise NotFound("Файл не найден")
        return target

    def delete(self, path: str) -> None:
        target = (self._base_dir / path).resolve()
        if target.is_relative_to(self._base_dir):
            target.unlink(missing_ok=True)
