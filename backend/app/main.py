"""BuckWise API — production-oriented FastAPI application."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.errors import log_server_exception, public_error_message
from app.api.routes import advisor, analytics, categories, dashboard, deals, expenses, health, imports, seed
from app.api.routes import settings as settings_routes
from app.config import get_settings
from app.database import SessionLocal, init_db
from app.services.llm_gateway import configure_logging
from app.services.seed_service import SeedService
import logging


@asynccontextmanager
async def lifespan(app: FastAPI):
    cfg = get_settings()
    configure_logging(logging.DEBUG if cfg.debug else logging.INFO)
    init_db()
    db = SessionLocal()
    try:
        SeedService(db).seed_categories()
    finally:
        db.close()
    yield


def create_app() -> FastAPI:
    cfg = get_settings()
    app = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health.router, prefix="/api/v1")
    app.include_router(expenses.router, prefix="/api/v1")
    app.include_router(categories.router, prefix="/api/v1")
    app.include_router(analytics.router, prefix="/api/v1")
    app.include_router(dashboard.router, prefix="/api/v1")
    app.include_router(advisor.router, prefix="/api/v1")
    app.include_router(imports.router, prefix="/api/v1")
    app.include_router(deals.router, prefix="/api/v1")
    app.include_router(seed.router, prefix="/api/v1")
    app.include_router(settings_routes.router, prefix="/api/v1")

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
        if exc.status_code >= 500:
            log_server_exception(exc, context="http")
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
        log_server_exception(exc, context="unhandled")
        return JSONResponse(status_code=500, content={"detail": public_error_message(exc)})

    return app


app = create_app()
