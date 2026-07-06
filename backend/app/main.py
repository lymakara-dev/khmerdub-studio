"""FastAPI application entry point."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from backend.app.api.errors import register_exception_handlers
from backend.app.api.middleware import RequestContextMiddleware
from backend.app.api.router import api_router
from backend.app.application.queue.engine import (
    dispose_queue_engine,
    initialize_queue_engine,
)
from backend.app.application.queue.recovery import run_startup_recovery
from backend.app.config import Settings, get_settings
from backend.app.infrastructure.database.session import (
    dispose_database,
    initialize_database,
)
from backend.app.infrastructure.logging import configure_logging

LOGGER = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the backend application."""
    app_settings = settings or get_settings()
    configure_logging(app_settings.log_level, app_settings.log_directory)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        LOGGER.info("Backend startup started")
        try:
            initialize_database(app_settings)
            initialize_queue_engine(app_settings)
            recovery_report = run_startup_recovery()
            LOGGER.info("Queue recovery report: %s", recovery_report)
        except Exception:
            LOGGER.exception("Backend startup failed")
            raise
        LOGGER.info("Backend startup completed")
        try:
            yield
        finally:
            dispose_queue_engine()
            dispose_database()
            LOGGER.info("Backend shutdown completed")

    application = FastAPI(
        title=app_settings.app_name,
        version=app_settings.app_version,
        lifespan=lifespan,
    )
    application.add_middleware(RequestContextMiddleware)
    register_exception_handlers(application)
    application.dependency_overrides[get_settings] = lambda: app_settings
    application.include_router(api_router)
    return application


app = create_app()
