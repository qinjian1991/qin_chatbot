from fastapi.testclient import TestClient

from backend.app.core.security import create_access_token
from backend.app.main import app
from backend.app.services.memory import (
    MemoryNotFoundError,
    MemoryUnavailableError,
    get_memory_service,
)


def _headers() -> dict[str, str]:
    token, _expires_in = create_access_token(1)
    return {"Authorization": f"Bearer {token}"}


class FakeMemoryService:
    available = True

    def __init__(self) -> None:
        self.updated = None
        self.deleted = []

    async def list_memories(self, user_id: int, limit: int):
        assert (user_id, limit) == (1, 20)
        return [
            {
                "id": "memory-1",
                "memory": "用户喜欢简洁回复",
                "created_at": "2026-08-06T10:00:00+00:00",
            }
        ]

    async def update_memory(self, user_id: int, memory_id: str, text: str):
        self.updated = (user_id, memory_id, text)
        return {"id": memory_id, "memory": text}

    async def delete_memory(self, user_id: int, memory_id: str):
        if memory_id == "other-user-memory":
            raise MemoryNotFoundError
        self.deleted.append((user_id, memory_id))

    async def delete_all_memories(self, user_id: int):
        self.deleted.append((user_id, "all"))


def test_memory_crud(client: TestClient) -> None:
    memory = FakeMemoryService()
    app.dependency_overrides[get_memory_service] = lambda: memory

    response = client.get("/api/v1/memories?limit=20", headers=_headers())
    assert response.status_code == 200
    assert response.json()[0]["memory"] == "用户喜欢简洁回复"

    response = client.patch(
        "/api/v1/memories/memory-1",
        json={"memory": "  用户偏好详细回复  "},
        headers=_headers(),
    )
    assert response.status_code == 200
    assert memory.updated == (1, "memory-1", "用户偏好详细回复")

    response = client.delete("/api/v1/memories/memory-1", headers=_headers())
    assert response.status_code == 204

    response = client.delete("/api/v1/memories", headers=_headers())
    assert response.status_code == 204

def test_memory_id_from_another_user_is_hidden(client: TestClient) -> None:
    app.dependency_overrides[get_memory_service] = lambda: FakeMemoryService()

    response = client.delete(
        "/api/v1/memories/other-user-memory",
        headers=_headers(),
    )

    assert response.status_code == 404


def test_memory_management_reports_unavailable(client: TestClient) -> None:
    class UnavailableMemory(FakeMemoryService):
        available = False

        async def list_memories(self, user_id: int, limit: int):
            raise MemoryUnavailableError

    app.dependency_overrides[get_memory_service] = lambda: UnavailableMemory()

    response = client.get("/api/v1/memories?limit=20", headers=_headers())

    assert response.status_code == 503
