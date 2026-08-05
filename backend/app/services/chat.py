from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.agents.chat_agent import ChatAgent
from backend.app.models import ChatSession
from backend.app.services.chat_sessions import get_owned_chat_session
from backend.app.services.chat_sessions import save_chat_exchange


async def complete_chat(
    db: AsyncSession,
    agent: ChatAgent,
    user_id: int,
    session_id: UUID,
    message: str,
) -> str:
    chat_session = await get_owned_chat_session(db, user_id, session_id)
    reply = await agent.ainvoke(message, str(session_id))
    await save_chat_exchange(db, chat_session, message, reply)
    return reply


async def prepare_streaming_chat(
    db: AsyncSession,
    user_id: int,
    session_id: UUID,
) -> ChatSession:
    return await get_owned_chat_session(db, user_id, session_id)
