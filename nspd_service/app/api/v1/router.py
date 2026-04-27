from fastapi import APIRouter

from app.api.v1.endpoints import health, settings, tasks

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(settings.router)
api_router.include_router(tasks.router)
