import json
import uuid
from pathlib import Path
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.integration.api.helpers import Headers
from tests.integration.api.scenarios import (
    Running,
    expire_lock,
    next_work,
    running_expert_campaign,
)

_UNSET: Any = object()


def _scores(running: Running, value: Any = 4) -> list[dict]:
    return [{"criterion_id": criterion["id"], "value": value} for criterion in running.criteria]


async def _send(
    client: AsyncClient,
    running: Running,
    reviewer: int,
    assignment_id: str,
    *,
    scores: Any = _UNSET,
    text: str | None = "Хорошая работа, но выводы слабые",
    audio: tuple[str, bytes, str] | None = None,
    transcript: str | None = None,
):
    data = {"scores": json.dumps(_scores(running) if scores is _UNSET else scores)}
    if isinstance(scores, str):
        data["scores"] = scores
    if text is not None:
        data["text"] = text
    if transcript is not None:
        data["transcript"] = transcript
    return await client.post(
        f"/api/assignments/{assignment_id}/feedback",
        data=data,
        files={"audio": audio} if audio else None,
        headers=running.reviewers[reviewer],
    )


async def _state(client: AsyncClient, running: Running, reviewer: int) -> dict:
    response = await client.get(
        f"/api/campaigns/{running.id}/queue", headers=running.reviewers[reviewer]
    )
    return response.json()


def _stored_files(upload_dir: Path) -> list[Path]:
    return [path for path in upload_dir.rglob("*") if path.is_file()]


async def test_text_feedback_completes_assignment(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    running = await running_expert_campaign(client, organizer_headers)
    assignment = (await next_work(client, running, 0)).json()

    response = await _send(client, running, 0, assignment["id"])

    assert response.status_code == 201, response.text
    feedback = response.json()
    assert feedback["assignment_id"] == assignment["id"]
    assert feedback["kind"] == "text"
    assert feedback["text"] == "Хорошая работа, но выводы слабые"
    assert feedback["has_audio"] is False
    assert sorted(feedback["scores"], key=lambda s: s["criterion_id"]) == sorted(
        _scores(running), key=lambda s: s["criterion_id"]
    )
    state = await _state(client, running, 0)
    assert state["current"] is None
    assert state["done_count"] == 1


async def test_after_feedback_queue_gives_next_work_and_never_the_done_one(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    running = await running_expert_campaign(client, organizer_headers, works=2, experts=2)
    first = (await next_work(client, running, 0)).json()
    await _send(client, running, 0, first["id"])

    second = (await next_work(client, running, 0)).json()
    await _send(client, running, 0, second["id"])
    exhausted = await next_work(client, running, 0)
    other = await next_work(client, running, 1)

    assert second["work"]["id"] == running.works[1]["id"]
    assert exhausted.status_code == 404
    assert other.status_code == 404  # обе работы уже проверены, N = 1


async def test_voice_feedback_is_stored_and_downloadable(
    client: AsyncClient, organizer_headers: Headers, upload_dir: Path
) -> None:
    running = await running_expert_campaign(client, organizer_headers)
    assignment = (await next_work(client, running, 0)).json()

    response = await _send(
        client,
        running,
        0,
        assignment["id"],
        text=None,
        audio=("voice.webm", b"OggS-voice-bytes", "audio/webm"),
        transcript="расшифровка",
    )

    assert response.status_code == 201, response.text
    feedback = response.json()
    assert (feedback["kind"], feedback["has_audio"]) == ("voice", True)
    assert (feedback["text"], feedback["transcript"]) == (None, "расшифровка")
    assert len(_stored_files(upload_dir)) == 1

    url = f"/api/feedback/{feedback['id']}/audio"
    by_author = await client.get(url, headers=running.reviewers[0])
    by_organizer = await client.get(url, headers=organizer_headers)
    by_stranger = await client.get(url, headers=running.reviewers[1])
    assert by_author.status_code == 200
    assert by_author.content == b"OggS-voice-bytes"
    assert by_author.headers["content-type"].startswith("audio/webm")
    assert by_organizer.status_code == 200
    assert by_stranger.status_code == 404


async def test_text_and_voice_together_is_voice_feedback_with_text(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    running = await running_expert_campaign(client, organizer_headers)
    assignment = (await next_work(client, running, 0)).json()

    response = await _send(
        client, running, 0, assignment["id"], audio=("v.ogg", b"voice", "audio/ogg; codecs=opus")
    )

    assert response.status_code == 201, response.text
    assert response.json()["kind"] == "voice"
    assert response.json()["text"] == "Хорошая работа, но выводы слабые"


async def test_feedback_needs_text_or_audio(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    running = await running_expert_campaign(client, organizer_headers)
    assignment = (await next_work(client, running, 0)).json()

    empty = await _send(client, running, 0, assignment["id"], text=None)
    blank = await _send(client, running, 0, assignment["id"], text="   ")

    assert (empty.status_code, blank.status_code) == (422, 422)
    assert (await _state(client, running, 0))["current"]["id"] == assignment["id"]


@pytest.mark.parametrize(
    "case",
    [
        "missing_criterion",
        "extra_criterion",
        "duplicate_criterion",
        "above_scale",
        "below_scale",
        "fractional",
        "not_a_number",
        "broken_json",
        "not_a_list",
        "empty",
    ],
)
async def test_invalid_scores_are_422_and_assignment_stays_open(
    client: AsyncClient, organizer_headers: Headers, case: str
) -> None:
    running = await running_expert_campaign(client, organizer_headers)
    assignment = (await next_work(client, running, 0)).json()
    valid = _scores(running)
    scores: Any = {
        "missing_criterion": valid[:1],
        "extra_criterion": [*valid, {"criterion_id": str(uuid.uuid4()), "value": 3}],
        "duplicate_criterion": [valid[0], valid[0]],
        "above_scale": _scores(running, 6),
        "below_scale": _scores(running, 0),
        "fractional": _scores(running, 3.5),
        "not_a_number": _scores(running, "отлично"),
        "broken_json": "[{",
        "not_a_list": {"criterion": 5},
        "empty": [],
    }[case]

    response = await _send(client, running, 0, assignment["id"], scores=scores)

    assert response.status_code == 422, response.text
    state = await _state(client, running, 0)
    assert state["current"]["id"] == assignment["id"]
    assert state["done_count"] == 0


async def test_criterion_of_another_campaign_is_rejected(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    running = await running_expert_campaign(client, organizer_headers, criteria=("Полнота",))
    other = await running_expert_campaign(client, organizer_headers, criteria=("Чужой",))
    assignment = (await next_work(client, running, 0)).json()

    response = await _send(client, running, 0, assignment["id"], scores=_scores(other))

    assert response.status_code == 422


async def test_scale_bounds_are_inclusive(client: AsyncClient, organizer_headers: Headers) -> None:
    running = await running_expert_campaign(
        client, organizer_headers, works=2, scale_min=0, scale_max=10
    )
    first = (await next_work(client, running, 0)).json()
    low = await _send(client, running, 0, first["id"], scores=_scores(running, 0))
    second = (await next_work(client, running, 0)).json()
    high = await _send(client, running, 0, second["id"], scores=_scores(running, 10))

    assert (low.status_code, high.status_code) == (201, 201)


async def test_cannot_send_feedback_for_someone_elses_assignment(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    running = await running_expert_campaign(client, organizer_headers)
    assignment = (await next_work(client, running, 0)).json()

    response = await _send(client, running, 1, assignment["id"])
    unknown = await _send(client, running, 0, str(uuid.uuid4()))

    assert (response.status_code, unknown.status_code) == (404, 404)


async def test_second_feedback_for_same_assignment_is_409(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    running = await running_expert_campaign(client, organizer_headers)
    assignment = (await next_work(client, running, 0)).json()
    await _send(client, running, 0, assignment["id"])

    response = await _send(client, running, 0, assignment["id"], text="Передумал")

    assert response.status_code == 409


async def test_feedback_after_lock_expired_is_409(
    client: AsyncClient, organizer_headers: Headers, db_session: AsyncSession
) -> None:
    running = await running_expert_campaign(client, organizer_headers, works=1)
    assignment = (await next_work(client, running, 0)).json()
    await expire_lock(db_session, assignment["id"])
    taken_over = await next_work(client, running, 1)

    late = await _send(client, running, 0, assignment["id"])
    in_time = await _send(client, running, 1, taken_over.json()["id"])

    assert late.status_code == 409
    assert in_time.status_code == 201


async def test_feedback_after_campaign_finished_is_409(
    client: AsyncClient, organizer_headers: Headers
) -> None:
    running = await running_expert_campaign(client, organizer_headers)
    assignment = (await next_work(client, running, 0)).json()
    await client.post(f"/api/campaigns/{running.id}/finish", headers=organizer_headers)

    response = await _send(client, running, 0, assignment["id"])

    assert response.status_code == 409


async def test_non_audio_upload_is_422_and_not_stored(
    client: AsyncClient, organizer_headers: Headers, upload_dir: Path
) -> None:
    running = await running_expert_campaign(client, organizer_headers)
    assignment = (await next_work(client, running, 0)).json()

    response = await _send(
        client, running, 0, assignment["id"], audio=("notes.txt", b"not audio", "text/plain")
    )

    assert response.status_code == 422
    assert _stored_files(upload_dir) == []
    assert (await _state(client, running, 0))["done_count"] == 0


async def test_too_large_audio_is_413_and_not_stored(
    client: AsyncClient, organizer_headers: Headers, upload_dir: Path
) -> None:
    running = await running_expert_campaign(client, organizer_headers)
    assignment = (await next_work(client, running, 0)).json()

    response = await _send(
        client, running, 0, assignment["id"], audio=("long.webm", b"x" * 5000, "audio/webm")
    )

    assert response.status_code == 413
    assert _stored_files(upload_dir) == []
    assert (await _state(client, running, 0))["done_count"] == 0


async def test_invalid_scores_do_not_leave_uploaded_audio(
    client: AsyncClient, organizer_headers: Headers, upload_dir: Path
) -> None:
    running = await running_expert_campaign(client, organizer_headers)
    assignment = (await next_work(client, running, 0)).json()

    response = await _send(
        client,
        running,
        0,
        assignment["id"],
        scores=_scores(running, 99),
        audio=("voice.webm", b"voice", "audio/webm"),
    )

    assert response.status_code == 422
    assert _stored_files(upload_dir) == []
