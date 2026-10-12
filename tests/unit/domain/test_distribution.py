import random
from collections import Counter

import pytest

from app.domain.distribution import NotEnoughWorks, distribute_peer_reviews


def _one_work_each(students: int) -> tuple[list[tuple[str, str]], list[str]]:
    reviewers = [f"s{n}" for n in range(students)]
    works = [(f"w{n}", f"s{n}") for n in range(students)]
    return works, reviewers


def _review_counts(result: dict[str, list[str]]) -> Counter[str]:
    return Counter(work for works in result.values() for work in works)


def test_each_student_gets_n_distinct_foreign_works_and_load_is_even() -> None:
    works, reviewers = _one_work_each(5)

    result = distribute_peer_reviews(works, reviewers, 2)

    assert set(result) == set(reviewers)
    for reviewer, assigned in result.items():
        assert len(assigned) == len(set(assigned)) == 2
        assert f"w{reviewer[1:]}" not in assigned
    assert set(_review_counts(result).values()) == {2}
    assert set(_review_counts(result)) == {work for work, _ in works}


def test_two_students_swap_works() -> None:
    works, reviewers = _one_work_each(2)

    assert distribute_peer_reviews(works, reviewers, 1) == {"s0": ["w1"], "s1": ["w0"]}


def test_author_of_two_works_gets_neither() -> None:
    works = [("w0", "s0"), ("w0b", "s0"), ("w1", "s1"), ("w2", "s2")]

    result = distribute_peer_reviews(works, ["s0", "s1", "s2"], 2)

    assert sorted(result["s0"]) == ["w1", "w2"]
    assert all(len(assigned) == 2 for assigned in result.values())
    assert "w1" not in result["s1"] and "w2" not in result["s2"]


def test_reviewer_without_own_work_also_gets_n() -> None:
    works, reviewers = _one_work_each(3)

    result = distribute_peer_reviews(works, [*reviewers, "guest"], 2)

    assert len(result["guest"]) == 2


def test_work_without_author_can_go_to_anyone() -> None:
    result = distribute_peer_reviews([("w0", None), ("w1", "s1")], ["s0", "s1"], 1)

    assert result["s1"] == ["w0"]
    assert len(result["s0"]) == 1


def test_n_equal_to_all_foreign_works() -> None:
    works, reviewers = _one_work_each(5)

    result = distribute_peer_reviews(works, reviewers, 4)

    for reviewer, assigned in result.items():
        assert sorted(assigned) == sorted(w for w, author in works if author != reviewer)


def test_not_enough_foreign_works_is_an_error() -> None:
    works, reviewers = _one_work_each(3)

    with pytest.raises(NotEnoughWorks) as error:
        distribute_peer_reviews(works, reviewers, 3)

    assert (error.value.available, error.value.required) == (2, 3)
    assert error.value.reviewer in reviewers


def test_author_of_many_works_may_lack_foreign_ones() -> None:
    works = [("a", "s0"), ("b", "s0"), ("c", "s1")]

    with pytest.raises(NotEnoughWorks) as error:
        distribute_peer_reviews(works, ["s0", "s1"], 2)

    assert error.value.reviewer == "s0"


@pytest.mark.parametrize("n", [0, -1])
def test_non_positive_n_assigns_nothing(n: int) -> None:
    works, reviewers = _one_work_each(3)

    assert distribute_peer_reviews(works, reviewers, n) == {r: [] for r in reviewers}


def test_no_reviewers_or_no_works() -> None:
    works, reviewers = _one_work_each(3)

    assert distribute_peer_reviews(works, [], 2) == {}
    with pytest.raises(NotEnoughWorks):
        distribute_peer_reviews([], reviewers, 1)


def test_result_is_deterministic() -> None:
    works, reviewers = _one_work_each(7)

    assert distribute_peer_reviews(works, reviewers, 3) == distribute_peer_reviews(
        works, reviewers, 3
    )


@pytest.mark.parametrize("seed", range(20))
def test_balance_survives_independent_shuffles_of_works_and_reviewers(seed: int) -> None:
    """Сервис перемешивает работы и участников независимо — баланс от порядка не зависит."""
    rng = random.Random(seed)
    students = rng.randint(3, 15)
    n = rng.randint(1, students - 1)
    works, reviewers = _one_work_each(students)
    rng.shuffle(works)
    rng.shuffle(reviewers)

    result = distribute_peer_reviews(works, reviewers, n)

    assert all(len(set(assigned)) == n for assigned in result.values())
    assert set(_review_counts(result).values()) == {n}
    assert len(_review_counts(result)) == students


@pytest.mark.parametrize("students", range(2, 13))
def test_invariants_hold_for_every_size(students: int) -> None:
    works, reviewers = _one_work_each(students)
    own = {author: work for work, author in works}

    for n in range(1, students):
        result = distribute_peer_reviews(works, reviewers, n)
        counts = _review_counts(result)

        for reviewer, assigned in result.items():
            assert len(assigned) == len(set(assigned)) == n
            assert own[reviewer] not in assigned
        assert max(counts.values()) - min(counts.get(w, 0) for w, _ in works) <= 1
