import asyncio
from types import SimpleNamespace

import pytest
from langchain.agents import create_agent
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    HumanMessage,
    RemoveMessage,
)
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph.message import REMOVE_ALL_MESSAGES

from backend.app.agents.chat_agent import agent as agent_module
from backend.app.agents.chat_agent.context_compression import (
    CONTEXT_SUMMARY_SOURCE,
    ConversationSummaryMiddleware,
    is_context_summary_event,
)
from backend.app.agents.chat_agent.prompts import (
    render_context_summary_system_prompt,
)


class StubSummaryModel:
    def __init__(self, response: str = "- 已确认事实：测试摘要") -> None:
        self.response = response
        self.calls = []
        self.error: Exception | None = None

    async def ainvoke(self, messages, config=None):
        self.calls.append((messages, config))
        if self.error is not None:
            raise self.error
        return AIMessage(content=self.response)


def _character_counter(messages) -> int:
    return sum(len(message.text) for message in messages)


def _middleware(
    model: StubSummaryModel,
    *,
    trigger_tokens: int = 25,
    keep_tokens: int = 15,
) -> ConversationSummaryMiddleware:
    return ConversationSummaryMiddleware(
        model=model,
        summary_system_prompt=render_context_summary_system_prompt(),
        trigger_tokens=trigger_tokens,
        keep_tokens=keep_tokens,
        token_counter=_character_counter,
    )


def test_context_compression_does_not_run_below_trigger() -> None:
    model = StubSummaryModel()
    middleware = _middleware(model)
    state = {
        "messages": [
            HumanMessage(content="111111"),
            AIMessage(content="222222"),
        ]
    }

    update = asyncio.run(middleware.abefore_model(state, runtime=None))

    assert update is None
    assert model.calls == []


def test_context_compression_keeps_complete_recent_turns() -> None:
    model = StubSummaryModel()
    middleware = _middleware(model)
    state = {
        "messages": [
            HumanMessage(content="111111"),
            AIMessage(content="222222"),
            HumanMessage(content="333333"),
            AIMessage(content="444444"),
            HumanMessage(content="555555"),
        ]
    }

    update = asyncio.run(middleware.abefore_model(state, runtime=None))

    assert update is not None
    replacement = update["messages"]
    assert isinstance(replacement[0], RemoveMessage)
    assert replacement[0].id == REMOVE_ALL_MESSAGES
    assert replacement[1].additional_kwargs["lc_source"] == CONTEXT_SUMMARY_SOURCE
    assert [message.content for message in replacement[2:]] == [
        "333333",
        "444444",
        "555555",
    ]

    summary_request, config = model.calls[0]
    assert summary_request[0].content == render_context_summary_system_prompt()
    summary_input = summary_request[1].content
    old_history, recent_history = summary_input.split("<recent_context>")
    assert "<messages_to_summarize>" in old_history
    assert "111111" in old_history
    assert "222222" in old_history
    assert "333333" not in old_history
    assert "333333" in recent_history
    assert "444444" in recent_history
    assert "555555" in recent_history
    assert config["metadata"]["lc_source"] == CONTEXT_SUMMARY_SOURCE


def test_context_compression_keeps_state_when_summary_fails() -> None:
    model = StubSummaryModel()
    model.error = RuntimeError("summary unavailable")
    middleware = _middleware(model, trigger_tokens=10, keep_tokens=5)
    state = {
        "messages": [
            HumanMessage(content="111111"),
            AIMessage(content="222222"),
            HumanMessage(content="333333"),
        ]
    }

    update = asyncio.run(middleware.abefore_model(state, runtime=None))

    assert update is None
    assert len(model.calls) == 1


def test_context_compression_keeps_state_when_summary_is_empty() -> None:
    model = StubSummaryModel(response="  ")
    middleware = _middleware(model, trigger_tokens=10, keep_tokens=5)
    state = {
        "messages": [
            HumanMessage(content="111111"),
            AIMessage(content="222222"),
            HumanMessage(content="333333"),
        ]
    }

    update = asyncio.run(middleware.abefore_model(state, runtime=None))

    assert update is None


@pytest.mark.parametrize(
    ("trigger_tokens", "keep_tokens"),
    [(0, 1), (10, 0), (10, 10), (10, 11)],
)
def test_context_compression_rejects_invalid_budgets(
    trigger_tokens: int,
    keep_tokens: int,
) -> None:
    with pytest.raises(ValueError):
        _middleware(
            StubSummaryModel(),
            trigger_tokens=trigger_tokens,
            keep_tokens=keep_tokens,
        )


def test_context_compression_rejects_empty_summary_prompt() -> None:
    with pytest.raises(ValueError, match="summary_system_prompt"):
        ConversationSummaryMiddleware(
            model=StubSummaryModel(),
            summary_system_prompt="  ",
            trigger_tokens=10,
            keep_tokens=5,
        )


def test_context_summary_stream_events_are_internal() -> None:
    assert is_context_summary_event({"lc_source": CONTEXT_SUMMARY_SOURCE}) is True
    assert is_context_summary_event({"lc_source": "model"}) is False
    assert is_context_summary_event({}) is False


def test_chat_agent_configures_context_compression(monkeypatch) -> None:
    settings = SimpleNamespace(
        openai_model="test-model",
        openai_api_key="test-key",
        openai_base_url="https://example.test/v1",
        chat_context_compression_trigger_tokens=120,
        chat_context_compression_keep_tokens=40,
    )
    model = StubSummaryModel()
    captured = {}

    monkeypatch.setattr(agent_module, "get_settings", lambda: settings)
    monkeypatch.setattr(agent_module, "ChatOpenAI", lambda **kwargs: model)
    monkeypatch.setattr(agent_module, "get_checkpointer", lambda: object())

    def create_agent(**kwargs):
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(agent_module, "create_agent", create_agent)

    agent_module.ChatAgent()

    assert len(captured["middleware"]) == 1
    middleware = captured["middleware"][0]
    assert isinstance(middleware, ConversationSummaryMiddleware)
    assert middleware.summary_system_prompt == render_context_summary_system_prompt()
    assert middleware.trigger_tokens == 120
    assert middleware.keep_tokens == 40


def test_create_agent_persists_compressed_context() -> None:
    async def run_agent():
        model = FakeListChatModel(
            responses=["第一次回复", "旧历史摘要", "第二次回复"],
        )
        middleware = ConversationSummaryMiddleware(
            model=model,
            summary_system_prompt=render_context_summary_system_prompt(),
            trigger_tokens=2,
            keep_tokens=1,
            token_counter=_character_counter,
        )
        agent = create_agent(
            model=model,
            tools=[],
            middleware=[middleware],
            checkpointer=InMemorySaver(),
        )
        config = {"configurable": {"thread_id": "compression-test"}}

        await agent.ainvoke(
            {"messages": [{"role": "user", "content": "第一次"}]},
            config,
        )
        return await agent.ainvoke(
            {"messages": [{"role": "user", "content": "第二次"}]},
            config,
        )

    result = asyncio.run(run_agent())

    assert result["messages"][-1].text == "第二次回复"
    assert result["messages"][0].additional_kwargs["lc_source"] == (
        CONTEXT_SUMMARY_SOURCE
    )


def test_chat_agent_stream_hides_summary_chunks() -> None:
    class StubCompiledAgent:
        async def astream(self, *args, **kwargs):
            yield AIMessageChunk(content="内部摘要"), {
                "lc_source": CONTEXT_SUMMARY_SOURCE,
            }
            yield AIMessageChunk(content="用户回复"), {}

    async def collect_chunks() -> list[str]:
        chat_agent = agent_module.ChatAgent.__new__(agent_module.ChatAgent)
        chat_agent.agent_instance = StubCompiledAgent()
        return [
            chunk
            async for chunk in chat_agent.astream(
                message="继续",
                session_id="test-session",
            )
        ]

    assert asyncio.run(collect_chunks()) == ["用户回复"]
