import json
from datetime import datetime, timezone
from uuid import UUID

from fastapi.testclient import TestClient

from backend.app.agents.chat_agent import get_chat_agent
from backend.app.core.database import get_db_session
from backend.app.core.security import create_access_token
from backend.app.main import app
from backend.app.models import ChatSession
from backend.app.services.memory import get_memory_service

SESSION_ID = "123e4567-e89b-12d3-a456-426614174000"


def _auth_headers() -> dict[str, str]:
    token, _expires_in = create_access_token(1)
    return {"Authorization": f"Bearer {token}"}


def _chat_headers(session_id: str = SESSION_ID) -> dict[str, str]:
    return {**_auth_headers(), "X-Session-ID": session_id}


class FakeAgent:
    async def ainvoke(
        self,
        message: str,
        session_id: str,
        memories: list[str],
    ) -> str:
        assert message == "你好"
        assert session_id == SESSION_ID
        assert memories == ["用户偏好简洁回复"]
        return "你好，有什么可以帮你？"

    async def astream(
        self,
        message: str,
        session_id: str,
        memories: list[str],
    ):
        assert message == "你好"
        assert session_id == SESSION_ID
        assert memories == ["用户偏好简洁回复"]
        yield "你好"
        yield "！"


class FakeMemoryService:
    available = True

    def __init__(self) -> None:
        self.recalled = []
        self.remembered = []

    async def recall_for_chat(self, user_id: int, query: str) -> list[str]:
        self.recalled.append((user_id, query))
        return ["用户偏好简洁回复"]

    async def remember_exchange_for_chat(
        self,
        user_id: int,
        session_id: UUID,
        user_message: str,
        assistant_message: str,
        *,
        agent_id: str,
        prior_messages=(),
    ) -> None:
        self.remembered.append(
            (
                user_id,
                session_id,
                user_message,
                assistant_message,
                agent_id,
                list(prior_messages),
            )
        )

    @property
    def extraction_context_message_limit(self) -> int:
        return 6


class FakeDbSession:
    def __init__(self) -> None:
        self.chat_session = ChatSession(
            id=UUID(SESSION_ID),
            user_id=1,
            title=None,
            is_deleted=False,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        self.messages = []
        self.scalars_result = []
        self.committed = False

    async def scalar(self, _statement):
        return self.chat_session

    async def scalars(self, _statement):
        return self.scalars_result

    def add_all(self, messages) -> None:
        self.messages.extend(messages)

    async def commit(self) -> None:
        self.committed = True


def _override_db(fake_db: FakeDbSession):
    async def dependency():
        yield fake_db

    return dependency


def test_chat(client: TestClient) -> None:
    fake_db = FakeDbSession()
    now = datetime.now(timezone.utc)
    fake_db.scalars_result = [
        SimpleMessage("assistant", "她叫小雅", now),
        SimpleMessage("user", "我有个妹妹", now),
    ]
    fake_memory = FakeMemoryService()
    app.dependency_overrides[get_chat_agent] = lambda: FakeAgent()
    app.dependency_overrides[get_db_session] = _override_db(fake_db)
    app.dependency_overrides[get_memory_service] = lambda: fake_memory

    try:
        response = client.post(
            "/api/v1/chat",
            json={"message": "你好"},
            headers=_chat_headers(),
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {"reply": "你好，有什么可以帮你？"}
    assert [message.role for message in fake_db.messages] == ["user", "assistant"]
    assert fake_db.committed is True
    assert fake_memory.recalled == [(1, "你好")]
    assert fake_memory.remembered == [
        (
            1,
            UUID(SESSION_ID),
            "你好",
            "你好，有什么可以帮你？",
            "chat_agent",
            [
                {"role": "user", "content": "我有个妹妹"},
                {"role": "assistant", "content": "她叫小雅"},
            ],
        )
    ]


def test_chat_rejects_empty_message(client: TestClient) -> None:
    app.dependency_overrides[get_chat_agent] = lambda: FakeAgent()
    app.dependency_overrides[get_db_session] = _override_db(FakeDbSession())
    app.dependency_overrides[get_memory_service] = lambda: FakeMemoryService()

    try:
        response = client.post(
            "/api/v1/chat",
            json={"message": ""},
            headers=_chat_headers(),
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422


def test_stream_chat_returns_sse_events(client: TestClient) -> None:
    fake_db = FakeDbSession()
    fake_memory = FakeMemoryService()
    app.dependency_overrides[get_chat_agent] = lambda: FakeAgent()
    app.dependency_overrides[get_db_session] = _override_db(fake_db)
    app.dependency_overrides[get_memory_service] = lambda: fake_memory

    response = client.post(
        "/api/v1/chat/stream",
        json={"message": "你好"},
        headers=_chat_headers(),
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert _parse_sse(response.text) == [
        ("token", {"content": "你好"}),
        ("token", {"content": "！"}),
        ("done", {}),
    ]
    assert [message.content for message in fake_db.messages] == ["你好", "你好！"]
    assert fake_memory.remembered == [
        (1, UUID(SESSION_ID), "你好", "你好！", "chat_agent", [])
    ]


def test_chat_requires_session_id_header(client: TestClient) -> None:
    response = client.post(
        "/api/v1/chat",
        json={"message": "你好"},
        headers=_auth_headers(),
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "Missing X-Session-ID header"}


def test_chat_rejects_invalid_session_id_header(client: TestClient) -> None:
    response = client.post(
        "/api/v1/chat",
        json={"message": "你好"},
        headers=_chat_headers("not-a-uuid"),
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "Invalid X-Session-ID header"}


def test_unrelated_route_ignores_invalid_session_id_header(
    client: TestClient,
) -> None:
    response = client.get(
        "/health",
        headers={"X-Session-ID": "not-a-uuid"},
    )

    assert response.status_code == 200


def _parse_sse(body: str) -> list[tuple[str, dict]]:
    events = []
    for block in body.strip().split("\n\n"):
        lines = block.splitlines()
        event = lines[0].removeprefix("event: ")
        data = json.loads(lines[1].removeprefix("data: "))
        events.append((event, data))
    return events


class SimpleMessage:
    def __init__(self, role: str, content: str, created_at: datetime) -> None:
        self.role = role
        self.content = content
        self.created_at = created_at
