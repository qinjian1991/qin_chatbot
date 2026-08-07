import pytest
from pydantic import ValidationError

from backend.app.core.config import Settings


def test_dotenv_has_priority_over_environment(
    monkeypatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "system-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://from-system.example/v1")
    monkeypatch.setenv("OPENAI_MODEL", "system-model")

    settings = Settings(_env_file="tests/fixtures/settings.env")

    assert settings.openai_api_key.get_secret_value() == "file-key"
    assert settings.openai_base_url == "https://from-file.example/v1"
    assert settings.openai_model == "file-model"
    assert settings.chat_context_compression_trigger_tokens == 5_000
    assert settings.chat_context_compression_keep_tokens == 1_800
    assert settings.chat_memory_search_top_k == 5
    assert settings.chat_memory_search_threshold == 0.3
    assert settings.chat_memory_extraction_context_turns == 3
    assert settings.chat_memory_extraction_context_max_chars == 6_000
    assert settings.siliconflow_embedding_model == "BAAI/bge-m3"


def test_context_compression_keep_budget_must_be_below_trigger() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            OPENAI_API_KEY="test-key",
            JWT_SECRET_KEY="test-only-jwt-secret-key-with-32-bytes",
            CHAT_CONTEXT_COMPRESSION_TRIGGER_TOKENS=100,
            CHAT_CONTEXT_COMPRESSION_KEEP_TOKENS=100,
        )
