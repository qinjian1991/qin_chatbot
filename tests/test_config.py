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
