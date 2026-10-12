import io

import pytest
from httpx import AsyncClient
from openpyxl import load_workbook
from sqlalchemy.ext.asyncio import AsyncSession

from tests.integration.api.helpers import Headers, create_campaign
from tests.integration.api.scenarios import (
    Running,
    next_work,
    review_next,
    running_expert_campaign,
    running_p2p_campaign,
)

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


async def _results(client: AsyncClient, organizer: Headers, running: Running) -> dict:
    response = await client.get(f"/api/campaigns/{running.id}/results", headers=organizer)
    assert response.status_code == 200, response.text
    return response.json()


async def test_statistics_per_criterion_and_between_reviewers(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    running = await running_expert_campaign(
        client, organizer_headers, works=1, experts=2, n_reviews_per_work=2
    )
    await review_next(client, running, 0, [5, 3], text="Первый отзыв")
    await review_next(client, running, 1, [4, 4], text="Второй отзыв")

    results = await _results(client, organizer_headers, running)

    work = results["works"][0]
    assert work["work"]["title"] == "Работа 1"
    assert work["reviews_count"] == 2
    completeness, design = work["criteria"]
    assert (completeness["title"], design["title"]) == ("Полнота", "Оформление")
    assert completeness["count"] == 2
    assert completeness["mean"] == pytest.approx(4.5)
    assert completeness["stddev"] == pytest.approx(0.5)
    assert (completeness["minimum"], completeness["maximum"]) == (4, 5)
    assert design["mean"] == pytest.approx(3.5)
    # Средние баллы отзывов: (5+3)/2 = 4 и (4+4)/2 = 4 — проверяющие сошлись.
    assert work["overall"]["mean"] == pytest.approx(4.0)
    assert work["overall"]["stddev"] == pytest.approx(0.0)
    assert work["overall"]["count"] == 2


async def test_review_details_are_listed_in_order_received(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    running = await running_expert_campaign(
        client, organizer_headers, works=1, experts=2, n_reviews_per_work=2
    )
    first = await review_next(client, running, 0, [5, 3], text="Первый отзыв")
    await review_next(
        client,
        running,
        1,
        [2, 4],
        text=None,
        transcript="расшифровка",
        audio=("voice.webm", b"voice", "audio/webm"),
    )

    reviews = (await _results(client, organizer_headers, running))["works"][0]["reviews"]

    assert [review["reviewer_name"] for review in reviews] == ["Эксперт 1", "Эксперт 2"]
    assert reviews[0]["feedback_id"] == first["feedback"]["id"]
    assert (reviews[0]["kind"], reviews[0]["text"], reviews[0]["has_audio"]) == (
        "text",
        "Первый отзыв",
        False,
    )
    assert reviews[0]["average"] == pytest.approx(4.0)
    assert [score["value"] for score in reviews[0]["scores"]] == [5, 3]
    assert (reviews[1]["kind"], reviews[1]["transcript"], reviews[1]["has_audio"]) == (
        "voice",
        "расшифровка",
        True,
    )
    assert reviews[1]["average"] == pytest.approx(3.0)


async def test_work_without_reviews_is_listed_with_empty_statistics(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    running = await running_expert_campaign(client, organizer_headers, works=2, experts=1)
    await review_next(client, running, 0, [5, 5])
    await next_work(client, running, 0)  # вторая работа взята, но не оценена

    results = await _results(client, organizer_headers, running)

    reviewed, untouched = results["works"]
    assert [work["work"]["title"] for work in results["works"]] == ["Работа 1", "Работа 2"]
    assert reviewed["reviews_count"] == 1
    assert untouched["reviews_count"] == 0
    assert untouched["reviews"] == []
    assert untouched["overall"] == {
        "count": 0,
        "mean": None,
        "stddev": None,
        "minimum": None,
        "maximum": None,
    }
    assert [c["mean"] for c in untouched["criteria"]] == [None, None]
    assert results["summary"] == {
        "works_total": 2,
        "works_reviewed": 1,
        "reviews_done": 1,
        "reviews_in_progress": 1,
        "reviews_expected": 2,
        "members_total": 1,
        "members_joined": 1,
    }


async def test_p2p_summary_counts_distributed_reviews_and_shows_authors(
    client: AsyncClient, organizer_headers: Headers, db_session: AsyncSession
) -> None:
    running = await running_p2p_campaign(
        client, organizer_headers, db_session, students=3, n_reviews_per_work=2
    )
    await review_next(client, running, 0, [4])

    results = await _results(client, organizer_headers, running)

    assert results["summary"]["reviews_expected"] == 6
    assert results["summary"]["reviews_done"] == 1
    assert results["summary"]["members_total"] == 3
    assert [work["work"]["author_name"] for work in results["works"]] == [
        "Студент 1",
        "Студент 2",
        "Студент 3",
    ]
    assert results["campaign"]["mode"] == "p2p"


async def test_results_of_empty_draft(client: AsyncClient, organizer_headers: Headers) -> None:
    campaign = await create_campaign(client, organizer_headers)

    response = await client.get(
        f"/api/campaigns/{campaign['id']}/results", headers=organizer_headers
    )

    assert response.status_code == 200
    assert response.json()["works"] == []
    assert response.json()["summary"]["reviews_expected"] == 0


@pytest.mark.parametrize("suffix", ["results", "results.xlsx"])
async def test_results_are_for_the_owner_only(
    client: AsyncClient,
    organizer_headers: Headers,
    other_organizer_headers: Headers,
    suffix: str,
) -> None:
    running = await running_expert_campaign(client, organizer_headers)
    url = f"/api/campaigns/{running.id}/{suffix}"

    foreign = await client.get(url, headers=other_organizer_headers)
    reviewer = await client.get(url, headers=running.reviewers[0])
    anonymous = await client.get(url)

    assert (foreign.status_code, reviewer.status_code, anonymous.status_code) == (404, 403, 401)


async def test_xlsx_export_contains_summary_and_reviews(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    running = await running_expert_campaign(
        client, organizer_headers, works=2, experts=2, n_reviews_per_work=2
    )
    await review_next(client, running, 0, [5, 3], text="Хорошо")
    await review_next(client, running, 1, [4, 4], text="=1+1")

    response = await client.get(
        f"/api/campaigns/{running.id}/results.xlsx", headers=organizer_headers
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == XLSX_MIME
    assert f"results-{running.id}.xlsx" in response.headers["content-disposition"]
    workbook = load_workbook(io.BytesIO(response.content))
    assert workbook.sheetnames == ["Сводка", "Отзывы"]
    summary = list(workbook["Сводка"].iter_rows(values_only=True))
    reviews = list(workbook["Отзывы"].iter_rows(values_only=True))
    assert len(summary) == 3  # заголовок + две работы
    assert summary[1][0] == "Работа 1"
    assert len(reviews) == 3  # заголовок + два отзыва
    assert "=1+1" not in [cell for row in reviews for cell in row]
    assert "'=1+1" in reviews[2]
