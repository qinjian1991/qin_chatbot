import asyncio
import logging
import os
from typing import Any

from backend.app.core.config import Settings, get_settings


logger = logging.getLogger(__name__)

MEMORY_COLLECTION_NAME = "chat_agent_memories"
MEMORY_EMBEDDING_DIMS = 1024

MEMORY_EXTRACTION_INSTRUCTIONS = """
你在为陪聊 Agent 提炼跨会话长期记忆。只保存用户明确表达、未来对理解用户仍有帮助的信息：
稳定偏好与交流边界、重要人物及关系、持续目标、稳定背景，以及用户对 Agent 互动方式的反馈。
不要保存寒暄、一次性事件、短期情绪、模型推测、人格或医疗诊断、用户未采纳的建议。
绝不保存密码、验证码、访问令牌、API Key 等认证凭据。
不得把助手的陈述当成用户事实。用户纠正旧事实时，以最新明确陈述为准。
只从 New Messages（最新一轮对话）提炼或修正记忆；历史消息只能用于消解最新一轮中的指代、省略和纠正对象，不得再次提炼历史事实。
信息不明确或没有长期价值时，不创建记忆。
""".strip()


def build_mem0_config(settings: Settings) -> dict[str, Any]:
    """Build the pinned Mem0 OSS configuration without exposing secrets."""
    api_key = settings.siliconflow_api_key
    if api_key is None:
        raise RuntimeError("SILICONFLOW_API_KEY is not configured")
    return {
        "vector_store": {
            "provider": "pgvector",
            "config": {
                "dbname": settings.database_name,
                "collection_name": MEMORY_COLLECTION_NAME,
                "embedding_model_dims": MEMORY_EMBEDDING_DIMS,
                "user": settings.database_user,
                "password": settings.database_password.get_secret_value(),
                "host": settings.database_host,
                "port": settings.database_port,
                "hnsw": True,
                "minconn": 1,
                "maxconn": max(1, settings.database_pool_size),
            },
        },
        "llm": {
            "provider": "openai",
            "config": {
                "model": settings.openai_model,
                "api_key": settings.openai_api_key.get_secret_value(),
                "openai_base_url": settings.openai_base_url,
                "temperature": 0.0,
            },
        },
        "embedder": {
            "provider": "openai",
            "config": {
                "model": settings.siliconflow_embedding_model,
                "api_key": api_key.get_secret_value(),
                "openai_base_url": settings.siliconflow_base_url,
            },
        },
        "history_db_path": ":memory:",
        "custom_instructions": MEMORY_EXTRACTION_INSTRUCTIONS,
    }


_memory_client: Any | None = None
_memory_initialized = False


async def open_memory_client() -> Any | None:
    """Initialize the process-wide Mem0 client, degrading to unavailable."""
    global _memory_client, _memory_initialized

    if _memory_initialized:
        return _memory_client
    _memory_initialized = True

    try:
        config = build_mem0_config(get_settings())

        def create_client() -> Any:
            os.environ["MEM0_TELEMETRY"] = "false"
            from mem0 import AsyncMemory

            return AsyncMemory.from_config(config)

        _memory_client = await asyncio.to_thread(create_client)
    except Exception:
        logger.exception("Long-term memory initialization failed")
        _memory_client = None
    return _memory_client


def get_memory_client() -> Any | None:
    if not _memory_initialized:
        raise RuntimeError("memory client is not initialized")
    return _memory_client


async def close_memory_client() -> None:
    """Release Mem0's pgvector and internal history resources."""
    global _memory_client, _memory_initialized

    client = _memory_client
    _memory_client = None
    _memory_initialized = False
    if client is None:
        return

    vector_store = getattr(client, "vector_store", None)
    pool = getattr(vector_store, "connection_pool", None)
    if pool is not None and callable(getattr(pool, "close", None)):
        await asyncio.to_thread(pool.close)
    close = getattr(client, "close", None)
    if callable(close):
        await asyncio.to_thread(close)
