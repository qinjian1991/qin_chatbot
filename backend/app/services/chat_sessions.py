from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.checkpointer import get_checkpointer
from backend.app.models import ChatMessage, ChatSession


class ChatSessionNotFoundError(LookupError):
    """Raised when a session is missing or belongs to another user."""


async def create_chat_session(
    db: AsyncSession,
    user_id: int,
    title: str | None = None,
) -> ChatSession:
    normalized_title = (title.strip() or None) if title is not None else None
    chat_session = ChatSession(
        id=uuid4(),
        user_id=user_id,
        title=normalized_title,
    )
    db.add(chat_session)
    await db.commit()
    await db.refresh(chat_session)
    return chat_session


async def list_chat_sessions(
    db: AsyncSession,
    user_id: int,
) -> list[ChatSession]:
    result = await db.scalars(
        select(ChatSession)
        .where(
            ChatSession.user_id == user_id,
            ChatSession.is_deleted.is_(False),
        )
        .order_by(ChatSession.updated_at.desc())
    )
    return list(result)


async def get_owned_chat_session(
    db: AsyncSession,
    user_id: int,
    session_id: UUID,
) -> ChatSession:
    chat_session = await db.scalar(
        select(ChatSession).where(
            ChatSession.id == session_id,
            ChatSession.user_id == user_id,
            ChatSession.is_deleted.is_(False),
        )
    )
    if chat_session is None:
        raise ChatSessionNotFoundError
    return chat_session


async def delete_chat_session(
    db: AsyncSession,
    user_id: int,
    session_id: UUID,
) -> None:
    chat_session = await get_owned_chat_session(db, user_id, session_id)
    chat_session.is_deleted = True
    chat_session.deleted_at = datetime.now(timezone.utc)
    await db.flush()
    await get_checkpointer().adelete_thread(str(session_id))
    await db.commit()


async def get_chat_history(
    db: AsyncSession,
    user_id: int,
    session_id: UUID,
    *,
    limit: int,
    before_id: int | None = None,
) -> list[ChatMessage]:
    await get_owned_chat_session(db, user_id, session_id)
    statement = select(ChatMessage).where(ChatMessage.session_id == session_id)
    if before_id is not None:
        statement = statement.where(ChatMessage.id < before_id)
    result = await db.scalars(
        statement.order_by(ChatMessage.id.desc()).limit(limit)
    )
    messages = list(result)
    messages.reverse()
    return messages


async def get_recent_chat_messages(
    db: AsyncSession,
    session_id: UUID,
    *,
    limit: int,
) -> list[ChatMessage]:
    """Return recent persisted messages for an already authorized session."""
    if limit <= 0:
        return []
    result = await db.scalars(
        select(ChatMessage)
        .where(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.id.desc())
        .limit(limit)
    )
    messages = list(result)
    messages.reverse()
    return messages


async def save_chat_exchange(
    db: AsyncSession,
    chat_session: ChatSession,
    user_message: str,
    assistant_message: str,
) -> None:
    db.add_all(
        [
            ChatMessage(
                session_id=chat_session.id,
                role="user",
                content=user_message,
            ),
            ChatMessage(
                session_id=chat_session.id,
                role="assistant",
                content=assistant_message,
            ),
        ]
    )
    now = datetime.now(timezone.utc)
    chat_session.updated_at = now
    if chat_session.title is None:
        chat_session.title = user_message.strip()[:255] or None
    await db.commit()
