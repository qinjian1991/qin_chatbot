from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.agents.chat_agent import CHAT_AGENT_ID, ChatAgent
from backend.app.models import ChatSession
from backend.app.services.chat_sessions import get_owned_chat_session
from backend.app.services.chat_sessions import get_recent_chat_messages
from backend.app.services.chat_sessions import save_chat_exchange
from backend.app.services.memory import MemoryService


async def complete_chat(
    db: AsyncSession,
    agent: ChatAgent,
    user_id: int,
    session_id: UUID,
    message: str,
    memory_service: MemoryService,
) -> str:
    chat_session = await get_owned_chat_session(db, user_id, session_id)
    memories = await memory_service.recall_for_chat(user_id, message)
    reply = await agent.ainvoke(message, str(session_id), memories)
    prior_messages = await get_memory_extraction_context(
        db,
        session_id,
        memory_service,
    )
    await save_chat_exchange(db, chat_session, message, reply)
    await memory_service.remember_exchange_for_chat(
        user_id,
        session_id,
        message,
        reply,
        agent_id=CHAT_AGENT_ID,
        prior_messages=prior_messages,
    )
    return reply


async def prepare_streaming_chat(
    db: AsyncSession,
    user_id: int,
    session_id: UUID,
) -> ChatSession:
    return await get_owned_chat_session(db, user_id, session_id)


async def get_memory_extraction_context(
    db: AsyncSession,
    session_id: UUID,
    memory_service: MemoryService,
) -> list[dict[str, str]]:
    """Load bounded current-session history used only to interpret a new turn."""
    messages = await get_recent_chat_messages(
        db,
        session_id,
        limit=memory_service.extraction_context_message_limit,
    )
    return [
        {"role": message.role, "content": message.content}
        for message in messages
    ]
