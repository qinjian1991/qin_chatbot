from datetime import datetime, timezone

import jwt
from fastapi.testclient import TestClient

from backend.app.core.config import settings
from backend.app.core.database import get_db_session
from backend.app.core.security import create_access_token, decode_access_token
from backend.app.core.security import hash_password
from backend.app.main import app
from backend.app.models import User


class FakeSession:
    def __init__(self, scalar_result=None) -> None:
        self.scalar_result = scalar_result
        self.added = None
        self.committed = False

    async def scalar(self, _statement):
        return self.scalar_result

    def add(self, instance) -> None:
        self.added = instance
        instance.id = 1
        instance.created_at = datetime.now(timezone.utc)

    async def commit(self) -> None:
        self.committed = True

    async def rollback(self) -> None:
        pass

    async def refresh(self, _instance) -> None:
        pass


def _override_session(fake_session: FakeSession):
    async def dependency():
        yield fake_session

    return dependency


def test_register_hashes_password(client: TestClient) -> None:
    fake_session = FakeSession()
    app.dependency_overrides[get_db_session] = _override_session(fake_session)

    response = client.post(
        "/api/v1/auth/register",
        json={
            "username": "Alice",
            "email": "Alice@example.com",
            "password": "correct-horse-battery-staple",
        },
    )

    assert response.status_code == 201
    assert response.json()["username"] == "alice"
    assert fake_session.committed is True
    assert fake_session.added.password_hash != "correct-horse-battery-staple"


def test_login_returns_valid_access_token(client: TestClient) -> None:
    user = User(
        id=1,
        username="alice",
        email="alice@example.com",
        password_hash=hash_password("correct-horse-battery-staple"),
        created_at=datetime.now(timezone.utc),
        is_deleted=False,
    )
    fake_session = FakeSession(user)
    app.dependency_overrides[get_db_session] = _override_session(fake_session)

    response = client.post(
        "/api/v1/auth/login",
        json={"username": "Alice", "password": "correct-horse-battery-staple"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["token_type"] == "bearer"
    assert decode_access_token(payload["access_token"]) == 1
    assert fake_session.committed is True


def test_protected_endpoint_rejects_missing_token(client: TestClient) -> None:
    response = client.post(
        "/api/v1/chat",
        json={"message": "你好"},
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_decode_access_token_rejects_wrong_token_type() -> None:
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": "1",
            "type": "refresh",
            "iat": now,
            "exp": now.timestamp() + 60,
            "iss": settings.jwt_issuer,
        },
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )

    try:
        decode_access_token(token)
    except ValueError:
        pass
    else:
        raise AssertionError("refresh token must not be accepted as an access token")


def test_create_access_token_contains_user_subject() -> None:
    token, expires_in = create_access_token(1)

    assert decode_access_token(token) == 1
    assert expires_in == settings.jwt_access_token_expire_minutes * 60
