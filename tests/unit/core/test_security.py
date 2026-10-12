import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import get_settings
from app.core.exceptions import Unauthorized
from app.core.security import create_access_token, decode_access_token, generate_invite_token


def test_token_round_trip() -> None:
    reviewer_id = uuid.uuid4()

    assert decode_access_token(create_access_token(reviewer_id)) == reviewer_id


def test_garbage_token_is_rejected() -> None:
    with pytest.raises(Unauthorized):
        decode_access_token("not-a-token")


def test_token_signed_with_other_key_is_rejected() -> None:
    forged = jwt.encode(
        {"sub": str(uuid.uuid4()), "exp": datetime.now(UTC) + timedelta(hours=1)},
        "x" * 40,
        algorithm="HS256",
    )

    with pytest.raises(Unauthorized):
        decode_access_token(forged)


def test_expired_token_is_rejected() -> None:
    expired = jwt.encode(
        {"sub": str(uuid.uuid4()), "exp": datetime.now(UTC) - timedelta(seconds=1)},
        get_settings().secret_key,
        algorithm="HS256",
    )

    with pytest.raises(Unauthorized):
        decode_access_token(expired)


def test_token_without_uuid_subject_is_rejected() -> None:
    odd = jwt.encode(
        {"sub": "admin", "exp": datetime.now(UTC) + timedelta(hours=1)},
        get_settings().secret_key,
        algorithm="HS256",
    )

    with pytest.raises(Unauthorized):
        decode_access_token(odd)


def test_token_without_expiry_is_rejected() -> None:
    eternal = jwt.encode({"sub": str(uuid.uuid4())}, get_settings().secret_key, algorithm="HS256")

    with pytest.raises(Unauthorized):
        decode_access_token(eternal)


def test_invite_tokens_are_long_and_unique() -> None:
    tokens = {generate_invite_token() for _ in range(50)}

    assert len(tokens) == 50
    assert all(32 <= len(token) <= 64 for token in tokens)
