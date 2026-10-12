import pytest

from app.domain.aggregation import Stats, summarize


def test_summary_of_several_scores() -> None:
    stats = summarize([4, 5, 3])

    assert stats.count == 3
    assert stats.mean == pytest.approx(4.0)
    assert stats.stddev == pytest.approx(0.8165, abs=1e-4)
    assert (stats.minimum, stats.maximum) == (3, 5)


def test_single_score_has_zero_spread() -> None:
    assert summarize([5]) == Stats(count=1, mean=5.0, stddev=0.0, minimum=5, maximum=5)


def test_identical_scores_have_zero_spread() -> None:
    assert summarize([3, 3, 3]).stddev == 0.0


def test_empty_input_has_no_statistics() -> None:
    assert summarize([]) == Stats(count=0, mean=None, stddev=None, minimum=None, maximum=None)


def test_accepts_any_iterable() -> None:
    assert summarize(value for value in (1, 2)).mean == pytest.approx(1.5)
