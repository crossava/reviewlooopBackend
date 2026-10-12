"""Распределение работ в режиме peer-to-peer: каждому — N чужих работ, свою — никогда."""

from collections.abc import Hashable, Sequence


class NotEnoughWorks(ValueError):
    """Участнику не хватает чужих работ, чтобы получить требуемое число проверок."""

    def __init__(self, reviewer: Hashable, available: int, required: int) -> None:
        super().__init__(f"доступно {available} чужих работ из {required} требуемых")
        self.reviewer = reviewer
        self.available = available
        self.required = required


def distribute_peer_reviews[W: Hashable, R: Hashable](
    works: Sequence[tuple[W, R | None]], reviewers: Sequence[R], n: int
) -> dict[R, list[W]]:
    """Назначить каждому проверяющему `n` чужих работ.

    `works` — пары (работа, автор); работы и проверяющие во входе не повторяются.
    Функция детерминирована: случайность (перемешивание входа) — забота вызывающего.

    Идём кругами: в каждом круге каждый проверяющий берёт допустимую работу с наименьшим числом
    уже назначенных проверок; при равенстве — первую по кругу после своей собственной. Когда у
    каждого ровно одна работа, выходит циклический сдвиг: каждая работа получает ровно `n` проверок.
    """
    result: dict[R, list[W]] = {reviewer: [] for reviewer in reviewers}
    if n <= 0 or not reviewers:
        return result

    for reviewer in reviewers:
        available = sum(1 for _, author in works if author != reviewer)
        if available < n:
            raise NotEnoughWorks(reviewer, available, n)

    first_own: dict[R, int] = {}
    for index, (_, author) in enumerate(works):
        if author is not None:
            first_own.setdefault(author, index)

    review_counts: dict[W, int] = {work: 0 for work, _ in works}
    total = len(works)
    for _ in range(n):
        for index, reviewer in enumerate(reviewers):
            start = first_own.get(reviewer, index - 1) + 1
            already = set(result[reviewer])
            chosen: W | None = None
            for step in range(total):
                work, author = works[(start + step) % total]
                if author == reviewer or work in already:
                    continue
                if chosen is None or review_counts[work] < review_counts[chosen]:
                    chosen = work
            assert chosen is not None  # гарантировано проверкой available >= n выше
            result[reviewer].append(chosen)
            review_counts[chosen] += 1
    return result
