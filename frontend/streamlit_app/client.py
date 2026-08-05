import json
from collections.abc import Iterator
from typing import Any

import httpx


class ChatApiError(Exception):
    """Raised when the backend chat API cannot return a valid reply."""


class ChatApiClient:
    """Small HTTP client for the Qin Chatbot backend."""

    def __init__(
        self,
        base_url: str,
        timeout: float = 60,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            transport=transport,
        )

    def register(
        self,
        username: str,
        password: str,
        email: str | None = None,
    ) -> None:
        """Create a user account."""
        payload = {"username": username, "password": password, "email": email}
        self._post_json("/api/v1/auth/register", payload)

    def login(self, username: str, password: str) -> str:
        """Authenticate and return a JWT access token."""
        payload = self._post_json(
            "/api/v1/auth/login",
            {"username": username, "password": password},
        )
        access_token = payload.get("access_token")
        if not isinstance(access_token, str):
            raise ChatApiError("后端返回了无法识别的登录响应。")
        return access_token

    def create_chat_session(
        self,
        access_token: str,
        title: str | None = None,
    ) -> dict[str, Any]:
        return self._post_json(
            "/api/v1/chat-sessions",
            {"title": title},
            access_token=access_token,
        )

    def list_chat_sessions(self, access_token: str) -> list[dict[str, Any]]:
        payload = self._request_json(
            "GET",
            "/api/v1/chat-sessions",
            access_token=access_token,
        )
        if not isinstance(payload, list) or not all(
            isinstance(item, dict) for item in payload
        ):
            raise ChatApiError("后端返回了无法识别的会话列表。")
        return payload

    def delete_chat_session(self, session_id: str, access_token: str) -> None:
        self._request(
            "DELETE",
            f"/api/v1/chat-sessions/{session_id}",
            access_token=access_token,
        )

    def get_chat_history(
        self,
        session_id: str,
        access_token: str,
    ) -> list[dict[str, Any]]:
        payload = self._request_json(
            "GET",
            f"/api/v1/chat-sessions/{session_id}/messages",
            access_token=access_token,
        )
        if not isinstance(payload, list) or not all(
            isinstance(item, dict) for item in payload
        ):
            raise ChatApiError("后端返回了无法识别的消息历史。")
        return payload

    def chat(self, message: str, session_id: str, access_token: str) -> str:
        """Send a user message and return the assistant reply."""
        try:
            response = self._client.post(
                "/api/v1/chat",
                json={"message": message},
                headers=_chat_headers(access_token, session_id),
            )
        except httpx.RequestError as exc:
            raise ChatApiError("无法连接聊天服务，请确认后端已经启动。") from exc

        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise ChatApiError(
                f"聊天服务返回错误，状态码：{response.status_code}。"
            ) from exc

        try:
            payload: Any = response.json()
        except ValueError as exc:
            raise ChatApiError("后端返回了无法识别的响应格式。") from exc

        reply = payload.get("reply") if isinstance(payload, dict) else None
        if not isinstance(reply, str):
            raise ChatApiError("后端返回了无法识别的响应格式。")
        return reply

    def stream_chat(
        self,
        message: str,
        session_id: str,
        access_token: str,
    ) -> Iterator[str]:
        """Yield assistant text chunks from the backend SSE endpoint."""
        try:
            with self._client.stream(
                "POST",
                "/api/v1/chat/stream",
                json={"message": message},
                headers=_chat_headers(access_token, session_id),
            ) as response:
                response.raise_for_status()
                event = "message"
                for line in response.iter_lines():
                    if line.startswith("event: "):
                        event = line.removeprefix("event: ")
                    elif line.startswith("data: "):
                        data = _parse_sse_data(line.removeprefix("data: "))
                        if event == "token":
                            content = data.get("content")
                            if isinstance(content, str):
                                yield content
                        elif event == "error":
                            message_text = data.get("message")
                            raise ChatApiError(
                                message_text
                                if isinstance(message_text, str)
                                else "聊天服务暂时不可用。"
                            )
        except httpx.RequestError as exc:
            raise ChatApiError("无法连接聊天服务，请确认后端已经启动。") from exc
        except httpx.HTTPStatusError as exc:
            raise ChatApiError(
                f"聊天服务返回错误，状态码：{exc.response.status_code}。"
            ) from exc

    def close(self) -> None:
        """Release the underlying HTTP connection pool."""
        self._client.close()

    def _post_json(
        self,
        path: str,
        payload: dict[str, Any],
        *,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        data = self._request_json(
            "POST",
            path,
            payload=payload,
            access_token=access_token,
        )
        if not isinstance(data, dict):
            raise ChatApiError("后端返回了无法识别的响应格式。")
        return data

    def _request_json(
        self,
        method: str,
        path: str,
        *,
        payload: dict[str, Any] | None = None,
        access_token: str | None = None,
    ) -> Any:
        response = self._request(
            method,
            path,
            payload=payload,
            access_token=access_token,
        )
        try:
            return response.json()
        except ValueError as exc:
            raise ChatApiError("后端返回了无法识别的响应格式。") from exc

    def _request(
        self,
        method: str,
        path: str,
        *,
        payload: dict[str, Any] | None = None,
        access_token: str | None = None,
    ) -> httpx.Response:
        headers = (
            _authorization_headers(access_token)
            if access_token is not None
            else None
        )
        request_kwargs: dict[str, Any] = {"headers": headers}
        if payload is not None:
            request_kwargs["json"] = payload
        try:
            response = self._client.request(
                method,
                path,
                **request_kwargs,
            )
            response.raise_for_status()
            return response
        except httpx.RequestError as exc:
            raise ChatApiError("无法连接聊天服务，请确认后端已经启动。") from exc
        except httpx.HTTPStatusError as exc:
            raise ChatApiError(_error_detail(exc.response)) from exc


def _parse_sse_data(data: str) -> dict[str, Any]:
    try:
        payload = json.loads(data)
    except ValueError as exc:
        raise ChatApiError("后端返回了无法识别的流式响应。") from exc
    if not isinstance(payload, dict):
        raise ChatApiError("后端返回了无法识别的流式响应。")
    return payload


def _authorization_headers(access_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {access_token}"}


def _chat_headers(access_token: str, session_id: str) -> dict[str, str]:
    return {
        **_authorization_headers(access_token),
        "X-Session-ID": session_id,
    }


def _error_detail(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return f"聊天服务返回错误，状态码：{response.status_code}。"
    detail = payload.get("detail") if isinstance(payload, dict) else None
    return detail if isinstance(detail, str) else "聊天服务请求失败。"
