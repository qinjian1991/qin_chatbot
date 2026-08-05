import json

import httpx
import pytest

from frontend.streamlit_app.client import ChatApiClient, ChatApiError

SESSION_ID = "123e4567-e89b-12d3-a456-426614174000"
ACCESS_TOKEN = "test-access-token"


def test_chat_api_client_logs_in() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/auth/login"
        assert json.loads(request.content) == {
            "username": "alice",
            "password": "secret-password",
        }
        return httpx.Response(
            200,
            json={
                "access_token": ACCESS_TOKEN,
                "token_type": "bearer",
                "expires_in": 1800,
            },
        )

    client = ChatApiClient(
        "http://testserver",
        transport=httpx.MockTransport(handler),
    )
    try:
        assert client.login("alice", "secret-password") == ACCESS_TOKEN
    finally:
        client.close()


def test_chat_api_client_returns_reply() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/chat"
        assert request.method == "POST"
        assert request.headers["authorization"] == f"Bearer {ACCESS_TOKEN}"
        assert request.headers["x-session-id"] == SESSION_ID
        assert json.loads(request.content) == {"message": "你好"}
        return httpx.Response(200, json={"reply": "你好！"})

    client = ChatApiClient(
        "http://testserver",
        transport=httpx.MockTransport(handler),
    )

    try:
        assert client.chat("你好", SESSION_ID, ACCESS_TOKEN) == "你好！"
    finally:
        client.close()


def test_chat_api_client_translates_connection_errors() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection failed", request=request)

    client = ChatApiClient(
        "http://testserver",
        transport=httpx.MockTransport(handler),
    )

    try:
        with pytest.raises(ChatApiError, match="无法连接聊天服务"):
            client.chat("你好", SESSION_ID, ACCESS_TOKEN)
    finally:
        client.close()


def test_chat_api_client_streams_sse_tokens() -> None:
    body = (
        'event: token\ndata: {"content": "你"}\n\n'
        'event: token\ndata: {"content": "好"}\n\n'
        "event: done\ndata: {}\n\n"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/chat/stream"
        assert request.headers["authorization"] == f"Bearer {ACCESS_TOKEN}"
        assert request.headers["x-session-id"] == SESSION_ID
        assert json.loads(request.content) == {"message": "你好"}
        return httpx.Response(
            200,
            text=body,
            headers={"content-type": "text/event-stream"},
        )

    client = ChatApiClient(
        "http://testserver",
        transport=httpx.MockTransport(handler),
    )

    try:
        assert (
            "".join(client.stream_chat("你好", SESSION_ID, ACCESS_TOKEN))
            == "你好"
        )
    finally:
        client.close()
