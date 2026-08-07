import asyncio
from types import SimpleNamespace
from uuid import UUID

import pytest

from backend.app.core.config import Settings
from backend.app.core.memory import (
    MEMORY_COLLECTION_NAME,
    MEMORY_EMBEDDING_DIMS,
    build_mem0_config,
)
from backend.app.services.memory import MemoryNotFoundError, MemoryService


SESSION_ID = UUID("123e4567-e89b-12d3-a456-426614174000")


def _settings(**overrides) -> Settings:
    values = {
        "OPENAI_API_KEY": "chat-key",
        "OPENAI_BASE_URL": "https://chat.example/v1",
        "OPENAI_MODEL": "current-model",
        "JWT_SECRET_KEY": "test-only-jwt-secret-key-with-32-bytes",
        "SILICONFLOW_API_KEY": "embedding-key",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


class FakeMemoryClient:
    def __init__(self) -> None:
        self.search_kwargs = None
        self.add_kwargs = None
        self.memories = {
            "owned": {
                "id": "owned",
                "memory": "用户喜欢简洁回复",
                "user_id": "1",
            },
            "other": {
                "id": "other",
                "memory": "其他用户记忆",
                "user_id": "2",
            },
        }
        self.deleted = []
        self.vector_store = SimpleNamespace(
            connection_pool=SimpleNamespace(close=lambda: None)
        )

    async def search(self, query, **kwargs):
        self.search_kwargs = (query, kwargs)
        return {
            "results": [
                {"memory": "甲" * 1_500},
                {"memory": "乙" * 1_500},
            ]
        }

    async def add(self, messages, **kwargs):
        self.add_kwargs = (messages, kwargs)
        return {"results": []}

    async def get_all(self, **kwargs):
        return {"results": [self.memories["owned"]]}

    async def get(self, memory_id):
        if memory_id not in self.memories:
            raise ValueError("missing")
        return self.memories[memory_id]

    async def update(self, memory_id, text):
        self.memories[memory_id]["memory"] = text

    async def delete(self, memory_id):
        self.deleted.append(memory_id)

    async def delete_all(self, **kwargs):
        self.deleted.append(kwargs)

    def close(self):
        pass


def test_mem0_config_uses_existing_postgres_and_siliconflow() -> None:
    config = build_mem0_config(_settings())

    vector = config["vector_store"]["config"]
    embedder = config["embedder"]["config"]
    llm = config["llm"]["config"]
    assert vector["collection_name"] == MEMORY_COLLECTION_NAME
    assert vector["embedding_model_dims"] == MEMORY_EMBEDDING_DIMS
    assert vector["hnsw"] is True
    assert embedder == {
        "model": "BAAI/bge-m3",
        "api_key": "embedding-key",
        "openai_base_url": "https://api.siliconflow.cn/v1",
    }
    assert "embedding_dims" not in embedder
    assert llm["model"] == "current-model"
    assert llm["openai_base_url"] == "https://chat.example/v1"
    assert config["history_db_path"] == ":memory:"


def test_recall_is_user_scoped_and_bounded() -> None:
    client = FakeMemoryClient()
    service = MemoryService(client, _settings())

    memories = asyncio.run(service.recall_for_chat(1, "怎么回复？"))

    assert sum(map(len, memories)) == 2_000
    query, kwargs = client.search_kwargs
    assert query == "怎么回复？"
    assert kwargs["filters"] == {"user_id": "1"}
    assert kwargs["top_k"] == 5
    assert kwargs["threshold"] == 0.3


def test_chat_memory_failures_degrade_to_empty_results() -> None:
    class FailingClient(FakeMemoryClient):
        async def search(self, query, **kwargs):
            raise RuntimeError("backend down")

        async def add(self, messages, **kwargs):
            raise RuntimeError("backend down")

    service = MemoryService(FailingClient(), _settings())

    assert asyncio.run(service.recall_for_chat(1, "你好")) == []
    asyncio.run(
        service.remember_exchange_for_chat(
            1,
            SESSION_ID,
            "你好",
            "你好",
            agent_id="chat_agent",
        )
    )


def test_memory_write_records_agent_scope_and_session_metadata() -> None:
    client = FakeMemoryClient()
    service = MemoryService(client, _settings())

    asyncio.run(
        service.remember_exchange_for_chat(
            1,
            SESSION_ID,
            "你好",
            "你好",
            agent_id="chat_agent",
            prior_messages=[
                {"role": "user", "content": "我妹妹叫小雅"},
                {"role": "assistant", "content": "你们最近怎么样？"},
            ],
        )
    )

    messages, kwargs = client.add_kwargs
    assert messages == [
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "你好"},
    ]
    assert kwargs["user_id"] == "1"
    assert kwargs["agent_id"] == "chat_agent"
    assert kwargs["metadata"] == {
        "session_id": str(SESSION_ID),
    }
    assert "run_id" not in kwargs
    assert "我妹妹叫小雅" in kwargs["prompt"]
    assert "只从 New Messages" in kwargs["prompt"]
    assert "不得从 current_session_prior_context 单独提炼事实" in kwargs["prompt"]


def test_memory_extraction_context_is_bounded_from_the_most_recent_text() -> None:
    client = FakeMemoryClient()
    service = MemoryService(
        client,
        _settings(CHAT_MEMORY_EXTRACTION_CONTEXT_MAX_CHARS=500),
    )
    old_content = "旧" * 500
    recent_content = "妹妹小雅"

    asyncio.run(
        service.remember_exchange_for_chat(
            1,
            SESSION_ID,
            "她还是没回复",
            "听起来你很在意这件事。",
            agent_id="chat_agent",
            prior_messages=[
                {"role": "user", "content": old_content},
                {"role": "tool", "content": "不应进入"},
                {"role": "assistant", "content": recent_content},
            ],
        )
    )

    _messages, kwargs = client.add_kwargs
    assert old_content not in kwargs["prompt"]
    assert "不应进入" not in kwargs["prompt"]
    assert recent_content in kwargs["prompt"]


def test_single_memory_operations_enforce_user_ownership() -> None:
    client = FakeMemoryClient()
    service = MemoryService(client, _settings())

    with pytest.raises(MemoryNotFoundError):
        asyncio.run(service.delete_memory(1, "other"))

    asyncio.run(service.delete_memory(1, "owned"))
    assert client.deleted == ["owned"]
