import json
import logging
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends
from langchain_core.messages import AIMessageChunk
from pydantic import BaseModel, Field
from starlette.responses import StreamingResponse

from backend.app.agents.chat_agent import (
    build_agent_input,
    extract_reply,
    extract_text_chunk,
    get_chat_agent,
)

router = APIRouter(prefix="/api/v1", tags=["chat"])
logger = logging.getLogger(__name__)
AGENT_CONFIG = {"recursion_limit": 10}


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, description="The user's message")


class ChatResponse(BaseModel):
    reply: str


@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    agent: Any = Depends(get_chat_agent),
) -> ChatResponse:
    """Send one message to the chat agent and return its final reply."""
    result = await agent.ainvoke(
        build_agent_input(request.message),
        config=AGENT_CONFIG,
    )
    return ChatResponse(reply=extract_reply(result))


@router.post("/chat/stream")
async def stream_chat(
    request: ChatRequest,
    agent: Any = Depends(get_chat_agent),
) -> StreamingResponse:
    """Stream the chat agent's text as Server-Sent Events."""

    async def event_stream() -> AsyncIterator[str]:
        try:
            async for message, _metadata in agent.astream(
                build_agent_input(request.message),
                config=AGENT_CONFIG,
                stream_mode="messages",
            ):
                if not isinstance(message, AIMessageChunk):
                    continue
                text = extract_text_chunk(message)
                if text:
                    yield _sse_event("token", {"content": text})
        except Exception:
            logger.exception("Chat agent streaming failed")
            yield _sse_event("error", {"message": "聊天服务暂时不可用。"})
            return

        yield _sse_event("done", {})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


def _sse_event(event: str, data: dict[str, str]) -> str:
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"
