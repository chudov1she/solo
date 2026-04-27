from fastapi import APIRouter

from app.api.v1.endpoints import health, llm_profiles, platforms, realtime, regex_filters, runs, scheduler, settings, tasks

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(settings.router)
api_router.include_router(platforms.router)
api_router.include_router(regex_filters.router)
api_router.include_router(llm_profiles.router)
api_router.include_router(runs.router)
api_router.include_router(tasks.router)
api_router.include_router(realtime.router)
api_router.include_router(scheduler.router)
