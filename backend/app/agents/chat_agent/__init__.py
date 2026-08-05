"""Public interface for the chat agent package."""

from backend.app.agents.chat_agent.agent import (
    ChatAgent,
    get_chat_agent,
)

__all__ = [
    "ChatAgent",
    "get_chat_agent",
]
