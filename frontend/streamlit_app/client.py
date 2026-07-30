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

    def chat(self, message: str) -> str:
        """Send a user message and return the assistant reply."""
        try:
            response = self._client.post("/api/v1/chat", json={"message": message})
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

    def stream_chat(self, message: str) -> Iterator[str]:
        """Yield assistant text chunks from the backend SSE endpoint."""
        try:
            with self._client.stream(
                "POST",
                "/api/v1/chat/stream",
                json={"message": message},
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


def _parse_sse_data(data: str) -> dict[str, Any]:
    try:
        payload = json.loads(data)
    except ValueError as exc:
        raise ChatApiError("后端返回了无法识别的流式响应。") from exc
    if not isinstance(payload, dict):
        raise ChatApiError("后端返回了无法识别的流式响应。")
    return payload
