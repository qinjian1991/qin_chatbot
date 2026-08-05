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
