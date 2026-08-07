from typing import TypedDict

from langchain.agents.middleware import AgentMiddleware, ModelRequest
from langchain_core.messages import BaseMessage, HumanMessage


class ChatAgentContext(TypedDict):
    """Transient data available to one chat-agent invocation."""

    long_term_memories: list[str]


def inject_long_term_memory_message(
    messages: list[BaseMessage],
    memories: list[str],
) -> list[BaseMessage]:
    """Insert request-scoped memories before the latest real user message."""
    if not memories:
        return messages

    current_user_index = next(
        (
            index
            for index in range(len(messages) - 1, -1, -1)
            if isinstance(messages[index], HumanMessage)
        ),
        None,
    )
    if current_user_index is None:
        return messages

    memory_lines = "\n".join(f"- {memory}" for memory in memories)
    memory_message = HumanMessage(
        content=f"""<long_term_memory>
{memory_lines}
</long_term_memory>"""
    )
    return [
        *messages[:current_user_index],
        memory_message,
        *messages[current_user_index:],
    ]


class LongTermMemoryMiddleware(AgentMiddleware):
    """Inject recalled memories into only the current model request."""

    async def awrap_model_call(
        self,
        request: ModelRequest[ChatAgentContext],
        handler,
    ):
        context = request.runtime.context or {"long_term_memories": []}
        messages = inject_long_term_memory_message(
            request.messages,
            context.get("long_term_memories", []),
        )
        if messages is request.messages:
            return await handler(request)
        return await handler(request.override(messages=messages))


__all__ = [
    "ChatAgentContext",
    "LongTermMemoryMiddleware",
    "inject_long_term_memory_message",
]
