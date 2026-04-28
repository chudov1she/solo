from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_SERVICE_ROOT = Path(__file__).resolve().parent.parent.parent


def _normalize_sqlite_database_url(url: str) -> str:
    if not url.startswith("sqlite"):
        return url
    from sqlalchemy.engine.url import make_url

    u = make_url(url)
    if u.database in (None, "", ":memory:"):
        return url
    d = str(u.database)
    if d.startswith("/") or (len(d) > 2 and d[1] == ":"):
        return url
    resolved = (_SERVICE_ROOT / d).resolve()
    return f"sqlite:///{resolved.as_posix()}"


class Settings(BaseSettings):
    app_name: str = "Tenders Service"
    app_version: str = "0.1.0"
    api_prefix: str = "/api/v1"
    cors_allow_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    database_url: str = "sqlite:///./tenders.db"
    service_api_key: str = "tenders-dev-key-change-me"

    parse_execution_mode: str = "mock"  # mock | real
    browser_headless: bool = False  # false = окно Chromium (удобно отлаживать парсеры)
    browser_timeout_ms: int = 30_000

    # Ollama Cloud (OpenAI-compatible chat/completions).
    ollama_cloud_base_url: str = "https://ollama.com"
    ollama_cloud_api_key: str | None = None
    ollama_cloud_model: str = "gemma4:31b-cloud"

    # Legacy-поля Ollama оставлены для совместимости.
    ollama_base_url: str = ""
    ollama_model: str = "llama3.2"

    # SMTP (секреты и сервер — только из окружения; получатели и вкл/выкл — в настройках сервиса в БД)
    smtp_server: str = ""
    smtp_port: int = 587
    email_sender: str = ""
    email_password: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @field_validator("database_url", mode="after")
    @classmethod
    def _resolve_sqlite_relative_path(cls, v: str) -> str:
        return _normalize_sqlite_database_url(v)


settings = Settings()


def get_cors_allow_origins() -> list[str]:
    values = [item.strip() for item in settings.cors_allow_origins.split(",")]
    return [item for item in values if item]
