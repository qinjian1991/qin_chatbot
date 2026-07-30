import json

from langchain_core.messages import AIMessage, AIMessageChunk
from fastapi.testclient import TestClient

from backend.app.agents.chat_agent import get_chat_agent
from backend.app.main import app


class FakeAgent:
    async def ainvoke(self, input_data: dict, config: dict) -> dict:
        assert input_data == {
            "messages": [{"role": "user", "content": "你好"}],
        }
        assert config == {"recursion_limit": 10}
        return {"messages": [AIMessage(content="你好，有什么可以帮你？")]}

    async def astream(
        self,
        input_data: dict,
        config: dict,
        stream_mode: str,
    ):
        assert input_data == {
            "messages": [{"role": "user", "content": "你好"}],
        }
        assert config == {"recursion_limit": 10}
        assert stream_mode == "messages"
        yield AIMessageChunk(content="你好"), {"langgraph_node": "model"}
        yield AIMessageChunk(content="！"), {"langgraph_node": "model"}


def test_chat(client: TestClient) -> None:
    app.dependency_overrides[get_chat_agent] = lambda: FakeAgent()

    try:
        response = client.post("/api/v1/chat", json={"message": "你好"})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {"reply": "你好，有什么可以帮你？"}


def test_chat_rejects_empty_message(client: TestClient) -> None:
    response = client.post("/api/v1/chat", json={"message": ""})

    assert response.status_code == 422


def test_stream_chat_returns_sse_events(client: TestClient) -> None:
    app.dependency_overrides[get_chat_agent] = lambda: FakeAgent()

    response = client.post("/api/v1/chat/stream", json={"message": "你好"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert _parse_sse(response.text) == [
        ("token", {"content": "你好"}),
        ("token", {"content": "！"}),
        ("done", {}),
    ]


def _parse_sse(body: str) -> list[tuple[str, dict]]:
    events = []
    for block in body.strip().split("\n\n"):
        lines = block.splitlines()
        event = lines[0].removeprefix("event: ")
        data = json.loads(lines[1].removeprefix("data: "))
        events.append((event, data))
    return events
