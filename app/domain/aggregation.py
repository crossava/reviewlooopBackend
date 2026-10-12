"""Агрегаты поверх оценок, выставленных людьми. Сами оценки сервис не придумывает."""

from collections.abc import Iterable
from dataclasses import dataclass
from statistics import fmean, pstdev


@dataclass(frozen=True, slots=True)
class Stats:
    count: int
    mean: float | None
    stddev: float | None  # разброс: стандартное отклонение по всем собранным оценкам
    minimum: float | None
    maximum: float | None


def summarize(values: Iterable[float]) -> Stats:
    items = list(values)
    if not items:
        return Stats(count=0, mean=None, stddev=None, minimum=None, maximum=None)
    return Stats(
        count=len(items),
        mean=fmean(items),
        stddev=pstdev(items),
        minimum=min(items),
        maximum=max(items),
    )
