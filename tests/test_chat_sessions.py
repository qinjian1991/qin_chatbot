from datetime import datetime, timezone
from uuid import UUID

from fastapi.testclient import TestClient

from backend.app.core.database import get_db_session
from backend.app.core.security import create_access_token
from backend.app.main import app
from backend.app.models import ChatMessage, ChatSession
from backend.app.services import chat_sessions as chat_session_service

SESSION_ID = UUID("123e4567-e89b-12d3-a456-426614174000")


def _auth_headers() -> dict[str, str]:
    token, _expires_in = create_access_token(1)
    return {"Authorization": f"Bearer {token}"}


class FakeDbSession:
    def __init__(self) -> None:
        self.scalar_result = None
        self.scalars_result = []
        self.added = None
        self.committed = False
        self.flushed = False

    async def scalar(self, _statement):
        return self.scalar_result

    async def scalars(self, _statement):
        return self.scalars_result

    def add(self, instance) -> None:
        self.added = instance

    async def commit(self) -> None:
        self.committed = True

    async def flush(self) -> None:
        self.flushed = True

    async def refresh(self, instance) -> None:
        now = datetime.now(timezone.utc)
        instance.created_at = now
        instance.updated_at = now


class FakeCheckpointer:
    def __init__(self) -> None:
        self.deleted_thread_id = None

    async def adelete_thread(self, thread_id: str) -> None:
        self.deleted_thread_id = thread_id


def _override_db(fake_db: FakeDbSession):
    async def dependency():
        yield fake_db

    return dependency


def _chat_session() -> ChatSession:
    now = datetime.now(timezone.utc)
    return ChatSession(
        id=SESSION_ID,
        user_id=1,
        title="测试会话",
        is_deleted=False,
        created_at=now,
        updated_at=now,
    )


def test_create_chat_session(client: TestClient) -> None:
    fake_db = FakeDbSession()
    app.dependency_overrides[get_db_session] = _override_db(fake_db)

    response = client.post(
        "/api/v1/chat-sessions",
        json={"title": "新会话"},
        headers=_auth_headers(),
    )

    assert response.status_code == 201
    assert response.json()["title"] == "新会话"
    assert fake_db.added.user_id == 1
    assert fake_db.committed is True


def test_list_chat_sessions(client: TestClient) -> None:
    fake_db = FakeDbSession()
    fake_db.scalars_result = [_chat_session()]
    app.dependency_overrides[get_db_session] = _override_db(fake_db)

    response = client.get("/api/v1/chat-sessions", headers=_auth_headers())

    assert response.status_code == 200
    assert response.json()[0]["id"] == str(SESSION_ID)


def test_get_chat_history(client: TestClient) -> None:
    fake_db = FakeDbSession()
    fake_db.scalar_result = _chat_session()
    fake_db.scalars_result = [
        ChatMessage(
            id=2,
            session_id=SESSION_ID,
            role="assistant",
            content="你好！",
            created_at=datetime.now(timezone.utc),
        ),
        ChatMessage(
            id=1,
            session_id=SESSION_ID,
            role="user",
            content="你好",
            created_at=datetime.now(timezone.utc),
        ),
    ]
    app.dependency_overrides[get_db_session] = _override_db(fake_db)

    response = client.get(
        f"/api/v1/chat-sessions/{SESSION_ID}/messages",
        headers=_auth_headers(),
    )

    assert response.status_code == 200
    assert [message["role"] for message in response.json()] == [
        "user",
        "assistant",
    ]


def test_chat_history_hides_missing_or_foreign_session(client: TestClient) -> None:
    fake_db = FakeDbSession()
    app.dependency_overrides[get_db_session] = _override_db(fake_db)

    response = client.get(
        f"/api/v1/chat-sessions/{SESSION_ID}/messages",
        headers=_auth_headers(),
    )

    assert response.status_code == 404


def test_delete_chat_session(client: TestClient, monkeypatch) -> None:
    fake_db = FakeDbSession()
    chat_session = _chat_session()
    fake_db.scalar_result = chat_session
    checkpointer = FakeCheckpointer()
    monkeypatch.setattr(
        chat_session_service,
        "get_checkpointer",
        lambda: checkpointer,
    )
    app.dependency_overrides[get_db_session] = _override_db(fake_db)

    response = client.delete(
        f"/api/v1/chat-sessions/{SESSION_ID}",
        headers=_auth_headers(),
    )

    assert response.status_code == 204
    assert chat_session.is_deleted is True
    assert chat_session.deleted_at is not None
    assert checkpointer.deleted_thread_id == str(SESSION_ID)
