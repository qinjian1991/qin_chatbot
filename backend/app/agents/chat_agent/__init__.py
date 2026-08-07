"""Public interface for the chat agent package."""

from backend.app.agents.chat_agent.agent import (
    ChatAgent,
    get_chat_agent,
)

CHAT_AGENT_ID = "chat_agent"

__all__ = [
    "CHAT_AGENT_ID",
    "ChatAgent",
    "get_chat_agent",
]
