from pathlib import Path

import pytest
from httpx import AsyncClient

from tests.integration.api.helpers import (
    Headers,
    add_url_work,
    create_campaign,
    put_criteria,
    start_campaign,
)


async def _upload(
    client: AsyncClient,
    headers: Headers,
    campaign_id: str,
    content: bytes = b"%PDF-1.4 report",
    filename: str = "Отчёт Иванова.pdf",
    **form: str,
):
    return await client.post(
        f"/api/campaigns/{campaign_id}/works/upload",
        data={"title": "Курсовая"} | form,
        files={"file": (filename, content, "application/pdf")},
        headers=headers,
    )


def _stored_files(upload_dir: Path) -> list[Path]:
    return [path for path in upload_dir.rglob("*") if path.is_file()]


async def test_add_work_by_url(client: AsyncClient, organizer_headers: Headers) -> None:
    campaign = await create_campaign(client, organizer_headers)

    work = await add_url_work(
        client, organizer_headers, campaign["id"], title="Отчёт Ани", author_name="Аня"
    )

    assert work["kind"] == "url"
    assert work["url"] == "https://docs.google.com/document/d/1"
    assert work["title"] == "Отчёт Ани"
    assert work["author_name"] == "Аня"
    assert work["file_name"] is None
    assert work["author_member_id"] is None


@pytest.mark.parametrize("url", ["ftp://example.com/a", "javascript:alert(1)", "not a url", ""])
async def test_work_url_must_be_http(
    client: AsyncClient, organizer_headers: Headers, url: str
) -> None:
    campaign = await create_campaign(client, organizer_headers)

    response = await client.post(
        f"/api/campaigns/{campaign['id']}/works",
        json={"title": "Отчёт", "url": url},
        headers=organizer_headers,
    )

    assert response.status_code == 422


async def test_upload_and_download_file(
    client: AsyncClient, organizer_headers: Headers, upload_dir: Path
) -> None:
    campaign = await create_campaign(client, organizer_headers)

    uploaded = await _upload(client, organizer_headers, campaign["id"])

    assert uploaded.status_code == 201, uploaded.text
    work = uploaded.json()
    assert work["kind"] == "file"
    assert work["file_name"] == "Отчёт Иванова.pdf"
    assert work["url"] is None
    assert len(_stored_files(upload_dir)) == 1

    downloaded = await client.get(f"/api/works/{work['id']}/file", headers=organizer_headers)
    assert downloaded.status_code == 200
    assert downloaded.content == b"%PDF-1.4 report"
    assert "attachment" in downloaded.headers["content-disposition"]


async def test_very_long_file_name_is_shortened_keeping_extension(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    campaign = await create_campaign(client, organizer_headers)

    uploaded = await _upload(client, organizer_headers, campaign["id"], filename="а" * 400 + ".pdf")

    assert uploaded.status_code == 201, uploaded.text
    file_name = uploaded.json()["file_name"]
    assert len(file_name) <= 300
    assert file_name.endswith(".pdf")


async def test_download_requires_owner(
    client: AsyncClient, organizer_headers: Headers, other_organizer_headers: Headers
) -> None:
    campaign = await create_campaign(client, organizer_headers)
    work = (await _upload(client, organizer_headers, campaign["id"])).json()

    foreign = await client.get(f"/api/works/{work['id']}/file", headers=other_organizer_headers)
    anonymous = await client.get(f"/api/works/{work['id']}/file")

    assert foreign.status_code == 404
    assert anonymous.status_code == 401


async def test_download_of_url_work_is_404(client: AsyncClient, organizer_headers: Headers) -> None:
    campaign = await create_campaign(client, organizer_headers)
    work = await add_url_work(client, organizer_headers, campaign["id"])

    response = await client.get(f"/api/works/{work['id']}/file", headers=organizer_headers)

    assert response.status_code == 404


async def test_too_large_file_is_413_and_not_stored(
    client: AsyncClient, organizer_headers: Headers, upload_dir: Path
) -> None:
    campaign = await create_campaign(client, organizer_headers)

    response = await _upload(client, organizer_headers, campaign["id"], content=b"x" * 5000)

    assert response.status_code == 413
    assert _stored_files(upload_dir) == []
    listed = await client.get(f"/api/campaigns/{campaign['id']}/works", headers=organizer_headers)
    assert listed.json() == []


async def test_empty_file_is_422(client: AsyncClient, organizer_headers: Headers) -> None:
    campaign = await create_campaign(client, organizer_headers)

    response = await _upload(client, organizer_headers, campaign["id"], content=b"")

    assert response.status_code == 422


async def test_list_works_in_order_added(client: AsyncClient, organizer_headers: Headers) -> None:
    campaign = await create_campaign(client, organizer_headers)
    await add_url_work(client, organizer_headers, campaign["id"], title="Первая")
    await _upload(client, organizer_headers, campaign["id"], title="Вторая")

    response = await client.get(f"/api/campaigns/{campaign['id']}/works", headers=organizer_headers)

    assert [work["title"] for work in response.json()] == ["Первая", "Вторая"]


async def test_works_of_foreign_campaign_are_404(
    client: AsyncClient, organizer_headers: Headers, other_organizer_headers: Headers
) -> None:
    campaign = await create_campaign(client, organizer_headers)
    work = await add_url_work(client, organizer_headers, campaign["id"])
    url = f"/api/campaigns/{campaign['id']}/works"

    listed = await client.get(url, headers=other_organizer_headers)
    added = await client.post(
        url, json={"title": "Х", "url": "https://example.com"}, headers=other_organizer_headers
    )
    uploaded = await _upload(client, other_organizer_headers, campaign["id"])
    deleted = await client.delete(f"/api/works/{work['id']}", headers=other_organizer_headers)

    assert [r.status_code for r in (listed, added, uploaded, deleted)] == [404, 404, 404, 404]


async def test_p2p_work_requires_author(client: AsyncClient, organizer_headers: Headers) -> None:
    campaign = await create_campaign(client, organizer_headers, mode="p2p")

    by_url = await client.post(
        f"/api/campaigns/{campaign['id']}/works",
        json={"title": "Отчёт", "url": "https://example.com/doc"},
        headers=organizer_headers,
    )
    by_file = await _upload(client, organizer_headers, campaign["id"])

    assert by_url.status_code == 422
    assert by_file.status_code == 422


async def test_p2p_work_creates_student_member_for_author(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    campaign = await create_campaign(client, organizer_headers, mode="p2p")

    work = await add_url_work(client, organizer_headers, campaign["id"], author_name="Боря")

    members = (
        await client.get(f"/api/campaigns/{campaign['id']}/members", headers=organizer_headers)
    ).json()
    assert [(m["id"], m["display_name"], m["role"]) for m in members] == [
        (work["author_member_id"], "Боря", "student")
    ]


async def test_expert_works_can_be_added_after_start_but_p2p_cannot(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    expert = await create_campaign(client, organizer_headers)
    await put_criteria(client, organizer_headers, expert["id"], ["Полнота"])
    await add_url_work(client, organizer_headers, expert["id"])
    await start_campaign(client, organizer_headers, expert["id"])

    p2p = await create_campaign(client, organizer_headers, mode="p2p", n_reviews_per_work=1)
    await put_criteria(client, organizer_headers, p2p["id"], ["Полнота"])
    await add_url_work(client, organizer_headers, p2p["id"], author_name="Аня")
    await add_url_work(client, organizer_headers, p2p["id"], author_name="Боря")
    await start_campaign(client, organizer_headers, p2p["id"])

    late_expert = await client.post(
        f"/api/campaigns/{expert['id']}/works",
        json={"title": "Поздняя", "url": "https://example.com/late"},
        headers=organizer_headers,
    )
    late_p2p = await client.post(
        f"/api/campaigns/{p2p['id']}/works",
        json={"title": "Поздняя", "url": "https://example.com/late", "author_name": "Вера"},
        headers=organizer_headers,
    )

    assert late_expert.status_code == 201
    assert late_p2p.status_code == 409


async def test_delete_work_in_draft_removes_file_and_author(
    client: AsyncClient, organizer_headers: Headers, upload_dir: Path
) -> None:
    campaign = await create_campaign(client, organizer_headers, mode="p2p")
    work = (await _upload(client, organizer_headers, campaign["id"], author_name="Аня")).json()

    response = await client.delete(f"/api/works/{work['id']}", headers=organizer_headers)

    assert response.status_code == 204
    assert _stored_files(upload_dir) == []
    members = await client.get(
        f"/api/campaigns/{campaign['id']}/members", headers=organizer_headers
    )
    assert members.json() == []


async def test_delete_work_after_start_is_409(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    campaign = await create_campaign(client, organizer_headers)
    await put_criteria(client, organizer_headers, campaign["id"], ["Полнота"])
    work = await add_url_work(client, organizer_headers, campaign["id"])
    await start_campaign(client, organizer_headers, campaign["id"])

    response = await client.delete(f"/api/works/{work['id']}", headers=organizer_headers)

    assert response.status_code == 409


async def test_p2p_start_needs_more_works_than_reviews_per_student(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    campaign = await create_campaign(client, organizer_headers, mode="p2p", n_reviews_per_work=2)
    await put_criteria(client, organizer_headers, campaign["id"], ["Полнота"])
    await add_url_work(client, organizer_headers, campaign["id"], author_name="Аня")
    await add_url_work(client, organizer_headers, campaign["id"], author_name="Боря")

    too_few = await client.post(f"/api/campaigns/{campaign['id']}/start", headers=organizer_headers)
    await add_url_work(client, organizer_headers, campaign["id"], author_name="Вера")
    enough = await client.post(f"/api/campaigns/{campaign['id']}/start", headers=organizer_headers)

    assert too_few.status_code == 409
    assert enough.status_code == 200


async def test_deleting_draft_campaign_removes_uploaded_files(
    client: AsyncClient, organizer_headers: Headers, upload_dir: Path
) -> None:
    campaign = await create_campaign(client, organizer_headers)
    await _upload(client, organizer_headers, campaign["id"])

    response = await client.delete(f"/api/campaigns/{campaign['id']}", headers=organizer_headers)

    assert response.status_code == 204
    assert _stored_files(upload_dir) == []
