from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import (
    BaseSettings,
    DotEnvSettingsSource,
    EnvSettingsSource,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)


class Settings(BaseSettings):
    """Application settings loaded from environment variables or a .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    openai_api_key: SecretStr = Field(alias="OPENAI_API_KEY")
    openai_base_url: str = Field(
        default="https://api.openai.com/v1",
        alias="OPENAI_BASE_URL",
    )
    openai_model: str = Field(default="gpt-4.1-mini", alias="OPENAI_MODEL")
    chat_context_compression_trigger_tokens: int = Field(
        default=5_000,
        alias="CHAT_CONTEXT_COMPRESSION_TRIGGER_TOKENS",
        gt=0,
    )
    chat_context_compression_keep_tokens: int = Field(
        default=1_800,
        alias="CHAT_CONTEXT_COMPRESSION_KEEP_TOKENS",
        gt=0,
    )
    chat_memory_search_top_k: int = Field(
        default=5,
        alias="CHAT_MEMORY_SEARCH_TOP_K",
        ge=1,
        le=20,
    )
    chat_memory_search_threshold: float = Field(
        default=0.3,
        alias="CHAT_MEMORY_SEARCH_THRESHOLD",
        ge=0,
        le=1,
    )
    chat_memory_max_context_chars: int = Field(
        default=2_000,
        alias="CHAT_MEMORY_MAX_CONTEXT_CHARS",
        ge=200,
        le=20_000,
    )
    chat_memory_search_timeout_seconds: float = Field(
        default=3.0,
        alias="CHAT_MEMORY_SEARCH_TIMEOUT_SECONDS",
        gt=0,
        le=60,
    )
    chat_memory_write_timeout_seconds: float = Field(
        default=15.0,
        alias="CHAT_MEMORY_WRITE_TIMEOUT_SECONDS",
        gt=0,
        le=120,
    )
    chat_memory_extraction_context_turns: int = Field(
        default=3,
        alias="CHAT_MEMORY_EXTRACTION_CONTEXT_TURNS",
        ge=0,
        le=10,
    )
    chat_memory_extraction_context_max_chars: int = Field(
        default=6_000,
        alias="CHAT_MEMORY_EXTRACTION_CONTEXT_MAX_CHARS",
        ge=500,
        le=50_000,
    )
    siliconflow_api_key: SecretStr | None = Field(
        default=None,
        alias="SILICONFLOW_API_KEY",
    )
    siliconflow_base_url: str = Field(
        default="https://api.siliconflow.cn/v1",
        alias="SILICONFLOW_BASE_URL",
    )
    siliconflow_embedding_model: str = Field(
        default="BAAI/bge-m3",
        alias="SILICONFLOW_EMBEDDING_MODEL",
    )
    database_host: str = Field(default="127.0.0.1", alias="DATABASE_HOST")
    database_port: int = Field(default=5432, alias="DATABASE_PORT")
    database_user: str = Field(default="postgres", alias="DATABASE_USER")
    database_password: SecretStr = Field(
        default=SecretStr("postgres"),
        alias="DATABASE_PASSWORD",
    )
    database_name: str = Field(default="qin_chatbot", alias="DATABASE_NAME")
    database_pool_size: int = Field(default=5, alias="DATABASE_POOL_SIZE")
    database_max_overflow: int = Field(
        default=10,
        alias="DATABASE_MAX_OVERFLOW",
    )
    jwt_secret_key: SecretStr = Field(
        alias="JWT_SECRET_KEY",
        min_length=32,
    )
    jwt_algorithm: Literal["HS256"] = Field(
        default="HS256",
        alias="JWT_ALGORITHM",
    )
    jwt_issuer: str = Field(default="qin-chatbot", alias="JWT_ISSUER")
    jwt_access_token_expire_minutes: int = Field(
        default=720,
        alias="JWT_ACCESS_TOKEN_EXPIRE_MINUTES",
        gt=0,
    )

    @model_validator(mode="after")
    def validate_context_compression_budget(self) -> Self:
        """Ensure compression creates a meaningful high/low token range."""
        if (
            self.chat_context_compression_keep_tokens
            >= self.chat_context_compression_trigger_tokens
        ):
            raise ValueError(
                "CHAT_CONTEXT_COMPRESSION_KEEP_TOKENS must be less than "
                "CHAT_CONTEXT_COMPRESSION_TRIGGER_TOKENS"
            )
        return self

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: EnvSettingsSource,
        dotenv_settings: DotEnvSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Prefer project .env values over operating-system environment values."""
        return (
            init_settings,
            dotenv_settings,
            env_settings,
            file_secret_settings,
        )


@lru_cache
def get_settings() -> Settings:
    """Return one settings instance for the current process."""
    return Settings()


settings = get_settings()
