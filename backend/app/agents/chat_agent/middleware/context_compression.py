import logging
from collections.abc import Callable
from typing import Any

from langchain.agents.middleware import AgentMiddleware
from langchain.agents.middleware.types import AgentState
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import (
    AnyMessage,
    HumanMessage,
    RemoveMessage,
    SystemMessage,
    get_buffer_string,
)
from langchain_core.messages.utils import count_tokens_approximately
from langgraph.graph.message import REMOVE_ALL_MESSAGES
from langgraph.runtime import Runtime

from backend.app.core.config import get_settings

from ..prompts import render_context_summary_system_prompt

logger = logging.getLogger(__name__)

CONTEXT_SUMMARY_SOURCE = "companion_summary"

TokenCounter = Callable[[list[AnyMessage]], int]


class ConversationSummaryMiddleware(AgentMiddleware):
    """Compress old chat history into a companion-focused summary."""

    def __init__(
        self,
        model: BaseChatModel,
        *,
        summary_system_prompt: str | None = None,
        trigger_tokens: int | None = None,
        keep_tokens: int | None = None,
        token_counter: TokenCounter = count_tokens_approximately,
    ) -> None:
        if trigger_tokens is None or keep_tokens is None:
            settings = get_settings()
            if trigger_tokens is None:
                trigger_tokens = settings.chat_context_compression_trigger_tokens
            if keep_tokens is None:
                keep_tokens = settings.chat_context_compression_keep_tokens
        if summary_system_prompt is None:
            summary_system_prompt = render_context_summary_system_prompt()

        if trigger_tokens <= 0:
            raise ValueError("trigger_tokens must be greater than 0")
        if keep_tokens <= 0:
            raise ValueError("keep_tokens must be greater than 0")
        if keep_tokens >= trigger_tokens:
            raise ValueError("keep_tokens must be less than trigger_tokens")
        if not summary_system_prompt.strip():
            raise ValueError("summary_system_prompt must not be empty")

        self.model = model
        self.summary_system_prompt = summary_system_prompt
        self.trigger_tokens = trigger_tokens
        self.keep_tokens = keep_tokens
        self.token_counter = token_counter

    async def abefore_model(
        self,
        state: AgentState[Any],
        runtime: Runtime[Any],
    ) -> dict[str, Any] | None:
        """Summarize old messages before a model call when the soft limit is met."""
        messages = state["messages"]
        total_tokens = self.token_counter(messages)
        if total_tokens < self.trigger_tokens:
            return None

        cutoff = self._find_recent_context_cutoff(messages)
        if cutoff <= 0:
            return None

        old_messages = messages[:cutoff]
        recent_messages = messages[cutoff:]

        try:
            summary = await self._create_summary(
                messages_to_summarize=old_messages,
                recent_context=recent_messages,
            )
        except Exception:
            logger.warning(
                "Context compression skipped because summary generation failed",
                exc_info=True,
                extra={
                    "message_count": len(messages),
                    "estimated_tokens": total_tokens,
                },
            )
            return None

        if not summary:
            logger.warning(
                "Context compression skipped because the summary was empty",
                extra={
                    "message_count": len(messages),
                    "estimated_tokens": total_tokens,
                },
            )
            return None

        logger.info(
            "Context history compressed",
            extra={
                "message_count_before": len(messages),
                "summarized_message_count": len(old_messages),
                "preserved_message_count": len(recent_messages),
                "estimated_tokens_before": total_tokens,
            },
        )
        return {
            "messages": [
                RemoveMessage(id=REMOVE_ALL_MESSAGES),
                HumanMessage(
                    content=f"【此前会话摘要，仅作为背景】\n{summary}",
                    additional_kwargs={"lc_source": CONTEXT_SUMMARY_SOURCE},
                ),
                *recent_messages,
            ]
        }

    def _find_recent_context_cutoff(self, messages: list[AnyMessage]) -> int:
        """Return a cutoff that keeps recent messages and starts at a user turn."""
        if len(messages) < 2:
            return 0

        retained_tokens = 0
        cutoff = len(messages)

        for index in range(len(messages) - 1, -1, -1):
            message_tokens = max(1, self.token_counter([messages[index]]))
            if (
                cutoff < len(messages)
                and retained_tokens + message_tokens > self.keep_tokens
            ):
                break
            retained_tokens += message_tokens
            cutoff = index

        # Before a model call the newest message is the current user turn. If the
        # token boundary lands on an assistant message, include its preceding user
        # message as well so the retained context does not start mid-turn.
        while cutoff > 0 and not isinstance(messages[cutoff], HumanMessage):
            cutoff -= 1

        return cutoff

    async def _create_summary(
        self,
        messages_to_summarize: list[AnyMessage],
        recent_context: list[AnyMessage],
    ) -> str:
        old_history = get_buffer_string(
            messages_to_summarize,
            human_prefix="user",
            ai_prefix="assistant",
            format="xml",
        )
        recent_history = get_buffer_string(
            recent_context,
            human_prefix="user",
            ai_prefix="assistant",
            format="xml",
        )
        response = await self.model.ainvoke(
            [
                SystemMessage(content=self.summary_system_prompt),
                HumanMessage(
                    content=(
                        "<messages_to_summarize>\n"
                        f"{old_history}\n"
                        "</messages_to_summarize>\n\n"
                        "<recent_context>\n"
                        f"{recent_history}\n"
                        "</recent_context>"
                    )
                ),
            ],
            config={"metadata": {"lc_source": CONTEXT_SUMMARY_SOURCE}},
        )
        return response.text.strip()


def is_context_summary_event(metadata: dict[str, Any]) -> bool:
    """Return whether a streamed model event belongs to internal summarization."""
    return metadata.get("lc_source") == CONTEXT_SUMMARY_SOURCE


__all__ = [
    "CONTEXT_SUMMARY_SOURCE",
    "ConversationSummaryMiddleware",
    "is_context_summary_event",
]
