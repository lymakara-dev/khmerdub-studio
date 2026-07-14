"""Versioned API router registration."""

from fastapi import APIRouter

from backend.app.api.v1.events import router as events_router
from backend.app.api.v1.health import router as health_router
from backend.app.api.v1.jobs import router as jobs_router
from backend.app.api.v1.plugins import router as plugins_router
from backend.app.api.v1.projects import router as projects_router
from backend.app.api.v1.providers import router as providers_router
from backend.app.api.v1.queue import router as queue_router
from backend.app.api.v1.settings import router as settings_router
from backend.app.api.v1.system import router as system_router
from backend.app.api.v1.transcripts import router as transcripts_router
from backend.app.api.v1.videos import router as videos_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health_router)
api_router.include_router(projects_router)
api_router.include_router(videos_router)
api_router.include_router(queue_router)
api_router.include_router(jobs_router)
api_router.include_router(plugins_router)
api_router.include_router(transcripts_router)
api_router.include_router(events_router)
api_router.include_router(system_router)
api_router.include_router(settings_router)
api_router.include_router(providers_router)
