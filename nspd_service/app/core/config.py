from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Корень пакета сервиса (каталог `nspd_service/`), а не cwd процесса — важно для sqlite:///./nspd.db
# __file__ = .../app/core/config.py → parent ×3 = nspd_service/
_SERVICE_ROOT = Path(__file__).resolve().parent.parent.parent


def _normalize_sqlite_database_url(url: str) -> str:
    """Относительные пути SQLite привязываем к каталогу сервиса, а не к cwd uvicorn."""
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


def canonical_rosreestr_lk_api_url(url: str) -> str:
    """Документация ведёт на https://api-cloud.ru/apilk, рабочий endpoint — …/api/apilk.php (GET type=balance)."""
    u = (url or "").strip()
    if not u:
        return u
    lu = u.rstrip("/").lower()
    if lu in ("https://api-cloud.ru/apilk", "http://api-cloud.ru/apilk"):
        return "https://api-cloud.ru/api/apilk.php"
    return u


class Settings(BaseSettings):
    app_name: str = "NSPD Service"
    app_version: str = "0.1.0"
    api_prefix: str = "/api/v1"
    cors_allow_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    database_url: str = "sqlite:///./nspd.db"
    service_api_key: str = "change-me-nspd-service-api-key"
    realtime_token_ttl_seconds: int = 300
    task_created_by: str = "NSPD API"

    task_execution_mode: str = "emulated"
    rosreestr_api_key: str | None = None
    rosreestr_api_url: str = "https://api-cloud.ru/api/rosreestr.php"
    rosreestr_lk_api_url: str = "https://api-cloud.ru/api/apilk.php"  # не https://api-cloud.ru/apilk (страница доки)
    rosreestr_timeout_seconds: int = 120
    api_simulation_mode: bool = True
    use_map_generation: bool = False

    playwright_headless: bool = False
    playwright_default_navigation_timeout_ms: int = 180_000
    playwright_default_timeout_ms: int = 120_000
    playwright_user_agent: str | None = None
    map_browser_debug_log: bool = False
    map_page_settle_seconds: float = 8.0
    map_page_goto_timeout_ms: int = 180_000
    map_map_load_timeout_ms: int = 180_000

    object_storage_enabled: bool = False
    object_storage_provider: str = "s3"
    object_storage_endpoint_url: str | None = None
    object_storage_region: str = "ru-central1"
    object_storage_bucket: str | None = None
    object_storage_access_key: str | None = None
    object_storage_secret_key: str | None = None
    object_storage_public_base_url: str | None = None

    @field_validator("database_url", mode="after")
    @classmethod
    def _resolve_sqlite_relative_path(cls, v: str) -> str:
        return _normalize_sqlite_database_url(v)

    @field_validator("rosreestr_lk_api_url", mode="after")
    @classmethod
    def _normalize_rosreestr_lk_api_url(cls, v: str) -> str:
        return canonical_rosreestr_lk_api_url(v)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


settings = Settings()


def get_cors_allow_origins() -> list[str]:
    values = [item.strip() for item in settings.cors_allow_origins.split(",")]
    return [item for item in values if item]
