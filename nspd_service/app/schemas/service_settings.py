from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class ServiceSettingsPublic(BaseModel):
    """Текущие эффективные настройки (без секретов)."""

    model_config = ConfigDict(from_attributes=True)

    task_execution_mode: Literal["emulated", "real"] = Field(description="Режим выполнения задач: эмуляция или полный pipeline.")
    api_simulation_mode: bool = Field(description="Симуляция ответов API Росреестра без реальных запросов.")
    use_map_generation: bool = Field(description="Включить генерацию карт (Playwright).")
    rosreestr_timeout_seconds: int = Field(description="Таймаут HTTP к API Росреестра, сек.")
    rosreestr_api_url: str = Field(description="URL основного API объектов.")
    rosreestr_lk_api_url: str = Field(description="URL API личного кабинета (баланс и т.п.).")
    realtime_token_ttl_seconds: int = Field(description="Срок жизни short-lived токена для WebSocket/Socket.IO, сек.")
    task_created_by: str = Field(description="Подпись создателя задачи в отчётах/логах.")
    object_storage_enabled: bool = Field(description="Использовать объектное хранилище S3-совместимое.")
    object_storage_endpoint_url: str | None = Field(description="Endpoint S3 (например Yandex Object Storage).")
    object_storage_region: str = Field(description="Регион bucket.")
    object_storage_bucket: str | None = Field(description="Имя bucket.")
    object_storage_public_base_url: str | None = Field(description="Публичный базовый URL для ссылок на файлы.")
    playwright_headless: bool = Field(description="Headless-режим Chromium для карт.")
    playwright_default_navigation_timeout_ms: int = Field(description="Таймаут навигации Playwright по умолчанию, мс.")
    playwright_default_timeout_ms: int = Field(description="Таймаут действий Playwright по умолчанию, мс.")
    playwright_user_agent: str | None = Field(description="User-Agent браузера; пусто — встроенный Chrome UA.")
    map_browser_debug_log: bool = Field(description="Логировать консоль страницы, ошибки и провальные запросы.")
    map_page_settle_seconds: float = Field(description="Пауза после загрузки карты перед действиями, сек.")
    map_page_goto_timeout_ms: int = Field(description="Таймаут goto страницы карты, мс.")
    map_map_load_timeout_ms: int = Field(description="Таймаут ожидания загрузки карты, мс.")

    keys_overridden_from_database: list[str] = Field(
        description="Ключи, для которых в БД есть сохранённое значение (после init — все поддерживаемые ключи).",
    )


class ServiceSettingsUpdate(BaseModel):
    """Частичное обновление. Передайте null, чтобы сбросить ключ к значению из .env."""

    model_config = ConfigDict(extra="forbid")

    task_execution_mode: Literal["emulated", "real"] | None = None
    api_simulation_mode: bool | None = None
    use_map_generation: bool | None = None
    rosreestr_timeout_seconds: int | None = Field(default=None, ge=15, le=600)
    rosreestr_api_url: HttpUrl | None = None
    rosreestr_lk_api_url: HttpUrl | None = None
    realtime_token_ttl_seconds: int | None = Field(default=None, ge=30, le=86_400)
    task_created_by: str | None = Field(default=None, min_length=1, max_length=120)
    object_storage_enabled: bool | None = None
    object_storage_endpoint_url: str | None = Field(default=None, max_length=512)
    object_storage_region: str | None = Field(default=None, min_length=1, max_length=64)
    object_storage_bucket: str | None = None
    object_storage_public_base_url: str | None = Field(default=None, max_length=512)
    playwright_headless: bool | None = None
    playwright_default_navigation_timeout_ms: int | None = Field(default=None, ge=5000, le=600_000)
    playwright_default_timeout_ms: int | None = Field(default=None, ge=5000, le=600_000)
    playwright_user_agent: str | None = Field(default=None, max_length=512)
    map_browser_debug_log: bool | None = None
    map_page_settle_seconds: float | None = Field(default=None, gt=0, le=120)
    map_page_goto_timeout_ms: int | None = Field(default=None, ge=5000, le=600_000)
    map_map_load_timeout_ms: int | None = Field(default=None, ge=5000, le=600_000)
