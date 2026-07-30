from functools import lru_cache
from typing import Any

from langchain.agents import create_agent
from langchain_openai import ChatOpenAI

from backend.app.agents.chat_agent.prompts import SYSTEM_PROMPT
from backend.app.core.config import Settings, get_settings


def create_chat_agent(settings: Settings) -> Any:
    """Build the chat agent backed by an OpenAI-compatible API."""
    model = ChatOpenAI(
        model=settings.openai_model,
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url,
    )
    return create_agent(
        model=model,
        tools=[],
        system_prompt=SYSTEM_PROMPT,
    )


@lru_cache
def get_chat_agent() -> Any:
    """Create the application chat agent lazily and reuse it."""
    return create_chat_agent(get_settings())
