from typing import Any


def build_agent_input(message: str) -> dict[str, list[dict[str, str]]]:
    """Convert an API message into the input expected by create_agent."""
    return {"messages": [{"role": "user", "content": message}]}


def extract_reply(result: dict[str, Any]) -> str:
    """Extract the final assistant text from an agent result."""
    return _content_to_text(result["messages"][-1].content)


def extract_text_chunk(message: Any) -> str:
    """Extract displayable text from a streamed LangChain message chunk."""
    return _content_to_text(getattr(message, "content", ""))


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            block.get("text", "")
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        )
    return str(content) if content is not None else ""
