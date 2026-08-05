"""Jinja2 prompt templates used by the chat agent."""

from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

_PROMPTS_DIR = Path(__file__).parent
_ENVIRONMENT = Environment(
    loader=FileSystemLoader(_PROMPTS_DIR),
    autoescape=select_autoescape(),
    undefined=StrictUndefined,
    keep_trailing_newline=True,
)


def render_system_prompt(**context: Any) -> str:
    """Render the chat agent's system prompt."""
    template = _ENVIRONMENT.get_template("system_prompt.jinja2")
    return template.render(**context).strip()


def render_context_summary_system_prompt(**context: Any) -> str:
    """Render the system prompt used by the context summarization call."""
    template = _ENVIRONMENT.get_template(
        "context_summary_system_prompt.jinja2"
    )
    return template.render(**context).strip()


__all__ = [
    "render_context_summary_system_prompt",
    "render_system_prompt",
]
