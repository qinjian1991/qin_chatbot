from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.dependencies import get_current_user_id
from backend.app.core.database import get_db_session
from backend.app.models import ChatMessage, ChatSession
from backend.app.schemas.chat_session import ChatMessageResponse
from backend.app.schemas.chat_session import ChatSessionCreate, ChatSessionResponse
from backend.app.services.chat_sessions import ChatSessionNotFoundError
from backend.app.services.chat_sessions import create_chat_session
from backend.app.services.chat_sessions import delete_chat_session
from backend.app.services.chat_sessions import get_chat_history
from backend.app.services.chat_sessions import list_chat_sessions

router = APIRouter(prefix="/api/v1/chat-sessions", tags=["chat sessions"])


@router.post(
    "",
    response_model=ChatSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_session(
    request: ChatSessionCreate,
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db_session),
) -> ChatSession:
    return await create_chat_session(db, user_id, request.title)


@router.get("", response_model=list[ChatSessionResponse])
async def get_sessions(
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db_session),
) -> list[ChatSession]:
    return await list_chat_sessions(db, user_id)


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(
    session_id: UUID,
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db_session),
) -> Response:
    try:
        await delete_chat_session(db, user_id, session_id)
    except ChatSessionNotFoundError as exc:
        raise _session_not_found() from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{session_id}/messages",
    response_model=list[ChatMessageResponse],
)
async def get_session_messages(
    session_id: UUID,
    limit: int = Query(default=100, ge=1, le=200),
    before_id: int | None = Query(default=None, ge=1),
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db_session),
) -> list[ChatMessage]:
    try:
        return await get_chat_history(
            db,
            user_id,
            session_id,
            limit=limit,
            before_id=before_id,
        )
    except ChatSessionNotFoundError as exc:
        raise _session_not_found() from exc


def _session_not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Chat session not found")
