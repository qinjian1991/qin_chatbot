from collections.abc import AsyncIterator
from functools import lru_cache

from langchain.agents import create_agent
from langchain_core.messages import AIMessageChunk
from langchain_openai import ChatOpenAI

from backend.app.core.checkpointer import get_checkpointer
from backend.app.core.config import get_settings

from .context_compression import (
    ConversationSummaryMiddleware,
    is_context_summary_event,
)
from .messages import extract_reply, extract_text_chunk
from .prompts import (
    render_context_summary_system_prompt,
    render_system_prompt,
)


class ChatAgent:
    """Application-facing wrapper around the LangChain agent."""

    def __init__(self) -> None:
        settings = get_settings()
        self.model = ChatOpenAI(
            model=settings.openai_model,
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )
        self.system_prompt = render_system_prompt()
        self.context_summary_system_prompt = (
            render_context_summary_system_prompt()
        )
        self.checkpointer = get_checkpointer()
        middleware = [
            ConversationSummaryMiddleware(
                model=self.model,
                summary_system_prompt=self.context_summary_system_prompt,
                trigger_tokens=settings.chat_context_compression_trigger_tokens,
                keep_tokens=settings.chat_context_compression_keep_tokens,
            )
        ]

        self.agent_instance = create_agent(
            model=self.model,
            tools=[],
            system_prompt=self.system_prompt,
            checkpointer=self.checkpointer,
            middleware=middleware,
        )

    async def ainvoke(self, message: str, session_id: str) -> str:
        """Return the final text reply for a user message."""
        result = await self.agent_instance.ainvoke(
            {"messages": [{"role": "user", "content": message}]},
            config={
                "configurable": {"thread_id": session_id},
                "recursion_limit": 10,
            },
        )
        return extract_reply(result)

    async def astream(
        self,
        message: str,
        session_id: str,
    ) -> AsyncIterator[str]:
        """Yield text chunks for a user message."""
        async for chunk, _metadata in self.agent_instance.astream(
            {"messages": [{"role": "user", "content": message}]},
            config={
                "configurable": {"thread_id": session_id},
                "recursion_limit": 10,
            },
            stream_mode="messages",
        ):
            if is_context_summary_event(_metadata):
                continue
            if not isinstance(chunk, AIMessageChunk):
                continue
            text = extract_text_chunk(chunk)
            if text:
                yield text


@lru_cache()
def get_chat_agent() -> ChatAgent:
    return ChatAgent()
