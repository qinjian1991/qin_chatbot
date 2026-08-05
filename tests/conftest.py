import os

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault(
    "JWT_SECRET_KEY",
    "test-only-jwt-secret-key-with-32-bytes",
)

from backend.app.main import app
from backend.app.middleware import authentication


@pytest.fixture(autouse=True)
def mock_authenticated_user(monkeypatch) -> None:
    async def active_user_exists(user_id: int) -> bool:
        return user_id == 1

    monkeypatch.setattr(authentication, "_active_user_exists", active_user_exists)


@pytest.fixture
def client() -> TestClient:
    test_client = TestClient(app)
    yield test_client
    test_client.close()

    app.dependency_overrides.clear()
