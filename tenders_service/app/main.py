from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import get_cors_allow_origins, settings
from app.core import runtime as runtime_settings
from app.db.init_db import init_db
from app.db.session import SessionLocal
from app.services.parse_coordinator import coordinator
from app.services.parse_state_hub import hub as parse_state_hub
from app.services.scheduler_service import SchedulerService

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        runtime_settings.refresh_runtime_settings(db)
    finally:
        db.close()

    sched = SchedulerService(coordinator)
    app.state.scheduler_service = sched
    await sched.start()
    await parse_state_hub.start()
    logger.info("Tenders service started, scheduler=%s", sched.status())
    yield
    await parse_state_hub.shutdown()
    await sched.shutdown()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Парсинг тендеров: площадки, фильтры, LLM, прогоны, планировщик. Авторизация: X-API-Key или Bearer.",
    lifespan=lifespan,
    openapi_tags=[
        {"name": "Служебное", "description": "Health."},
        {"name": "Настройки", "description": "Глобальные параметры сервиса."},
        {"name": "Площадки", "description": "Вкл/выкл и глубина по дням."},
        {"name": "Regex", "description": "Правила и тест строки."},
        {"name": "LLM", "description": "Профили промптов и тест."},
        {"name": "Прогоны", "description": "Запуск и история."},
        {"name": "Задачи", "description": "Сохранённые наборы площадок для прогона."},
        {"name": "Realtime", "description": "Состояние активного прогона (polling + WebSocket)."},
        {"name": "Планировщик", "description": "Cron/interval задания."},
    ],
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_allow_origins(),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.api_prefix)
