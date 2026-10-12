from collections.abc import AsyncIterator
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class UrlWorkData:
    title: str
    url: str
    author_name: str | None = None


@dataclass(frozen=True, slots=True)
class FileWorkData:
    title: str
    original_name: str
    chunks: AsyncIterator[bytes]
    author_name: str | None = None
