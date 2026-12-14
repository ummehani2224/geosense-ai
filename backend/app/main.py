from contextlib import asynccontextmanager
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    ai_reports,
    assistant,
    auth,
    copilot,
    environment,
    forecasts,
    geo,
    government,
    health,
    jobs,
    knowledge,
    ml,
    reports_alerts,
    system,
)
from app.core.config import get_settings
from app.core.database import Base, engine
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
import app.models  # noqa: F401


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)
    # Ensure tables exist in local SQLite dev/test; PostgreSQL uses Alembic migrations in production
    if not settings.is_postgres:
        Base.metadata.create_all(bind=engine)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="GeoSense AI API",
        description=(
            "Satellite-Based Air Quality Downscaling, Pollution Forecasting and "
            "Environmental Risk Intelligence Platform — Intelligence beyond the visible."
        ),
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "X-Request-ID"],
    )

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = req_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    register_exception_handlers(app)

    prefix = settings.API_PREFIX
    app.include_router(system.router, prefix=prefix)
    app.include_router(auth.router, prefix=prefix)
    app.include_router(geo.router, prefix=prefix)
    app.include_router(environment.router, prefix=prefix)
    app.include_router(ml.router, prefix=prefix)
    app.include_router(forecasts.router, prefix=prefix)
    app.include_router(knowledge.router, prefix=prefix)
    app.include_router(health.router, prefix=prefix)
    app.include_router(government.router, prefix=prefix)
    app.include_router(ai_reports.router, prefix=prefix)
    app.include_router(copilot.router, prefix=prefix)
    app.include_router(jobs.router, prefix=prefix)
    app.include_router(reports_alerts.router, prefix=prefix)
    app.include_router(assistant.router, prefix=prefix)

    @app.get("/")
    def root():
        return {
            "name": settings.APP_NAME,
            "tagline": "Intelligence beyond the visible.",
            "api_prefix": settings.API_PREFIX,
            "docs": "/docs",
        }

    return app


app = create_app()
