import json
import logging
from collections.abc import AsyncIterator
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import StreamingResponse

from backend.app.agents.chat_agent import (
    ChatAgent,
    get_chat_agent,
)
from backend.app.api.dependencies import get_current_user_id, get_session_id
from backend.app.core.database import get_db_session
from backend.app.schemas.chat import ChatRequest, ChatResponse
from backend.app.services.chat import complete_chat, prepare_streaming_chat
from backend.app.services.chat_sessions import ChatSessionNotFoundError
from backend.app.services.chat_sessions import save_chat_exchange

router = APIRouter(prefix="/api/v1", tags=["chat"])
logger = logging.getLogger(__name__)


@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    session_id: UUID = Depends(get_session_id),
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db_session),
    agent: ChatAgent = Depends(get_chat_agent),
) -> ChatResponse:
    """Send one message to the chat agent and return its final reply."""
    try:
        reply = await complete_chat(
            db,
            agent,
            user_id,
            session_id,
            request.message,
        )
    except ChatSessionNotFoundError as exc:
        raise _session_not_found() from exc
    return ChatResponse(reply=reply)


@router.post("/chat/stream")
async def stream_chat(
    request: ChatRequest,
    session_id: UUID = Depends(get_session_id),
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db_session),
    agent: ChatAgent = Depends(get_chat_agent),
) -> StreamingResponse:
    """Stream the chat agent's text as Server-Sent Events."""
    try:
        chat_session = await prepare_streaming_chat(
            db,
            user_id,
            session_id,
        )
    except ChatSessionNotFoundError as exc:
        raise _session_not_found() from exc

    async def event_stream() -> AsyncIterator[str]:
        reply_parts: list[str] = []
        try:
            async for text in agent.astream(
                request.message,
                str(session_id),
            ):
                reply_parts.append(text)
                yield _sse_event("token", {"content": text})
            await save_chat_exchange(
                db,
                chat_session,
                request.message,
                "".join(reply_parts),
            )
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


def _session_not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Chat session not found")
