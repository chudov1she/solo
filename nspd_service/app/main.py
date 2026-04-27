from contextlib import asynccontextmanager
import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.v1.router import api_router
from app.core.config import get_cors_allow_origins, settings
from app.core import runtime as runtime_settings
from app.db.init_db import init_db
from app.db.session import SessionLocal
from app.services import system_state_service
from app.services.task_socketio_service import socketio_mount_app

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    runtime_settings.refresh_runtime_settings()
    if (settings.rosreestr_api_key or "").strip():
        db = SessionLocal()
        try:
            lk_url = runtime_settings.rosreestr_lk_api_url()
            logger.info("Старт: запрос баланса ЛК (GET type=balance), endpoint=%s", lk_url)
            system_state_service.refresh_balance_from_lk(db)
            db.commit()
            bal = system_state_service.get_api_balance(db)
            if bal is not None:
                logger.info("Баланс ЛК записан в system_state: %s", bal)
            else:
                logger.warning(
                    "Баланс ЛК после старта не получен (проверьте ROSREESTR_API_KEY и URL ЛК; "
                    "страница https://api-cloud.ru/apilk — это документация, API: …/api/apilk.php)"
                )
        except Exception:
            logger.exception("Не удалось обновить баланс ЛК при старте (system_state останется с прежним значением)")
        finally:
            db.close()
    yield


fastapi_app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Сервис выполнения задач NSPD: разбор входных данных, запросы к API Росреестра, "
        "генерация карт (Playwright), сборка Excel, объектное хранилище, realtime (WebSocket / Socket.IO). "
        "Авторизация HTTP — заголовок `X-API-Key` или `Authorization: Bearer <ключ>`."
    ),
    lifespan=lifespan,
    openapi_tags=[
        {"name": "Служебное", "description": "Проверка доступности процесса."},
        {"name": "Настройки", "description": "Параметры выполнения и интеграций (без секретов). Секреты задаются только в .env."},
        {"name": "Задачи", "description": "Жизненный цикл задач, файлы, предпросмотр, realtime."},
    ],
)

fastapi_app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_allow_origins(),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

fastapi_app.include_router(api_router, prefix=settings.api_prefix)

Path("storage/tasks").mkdir(parents=True, exist_ok=True)
fastapi_app.mount("/storage/tasks", StaticFiles(directory="storage/tasks"), name="task-storage")

app = socketio_mount_app(fastapi_app)
