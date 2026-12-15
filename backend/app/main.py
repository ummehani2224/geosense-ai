from contextlib import asynccontextmanager
import logging
import threading
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select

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
from app.core.database import Base, SessionLocal, engine
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
import app.models  # noqa: F401
from app.models import City, KnowledgeDocument, MLModel

logger = logging.getLogger(__name__)


def _bootstrap_demo_background() -> None:
    """Idempotently seed demo data, RAG knowledge base, and initial ML models on fresh cloud deploys (e.g. Render)."""
    db = SessionLocal()
    try:
        city_count = int(db.scalar(select(func.count(City.id))) or 0)
        if city_count == 0:
            from app.services.sample_data import seed_demonstration_data

            logger.info("AUTO_BOOTSTRAP_DEMO: Seeding demonstration cities, stations, and observations...")
            seed_demonstration_data(db, include_demo_users=True)

        kb_count = int(db.scalar(select(func.count(KnowledgeDocument.id))) or 0)
        if kb_count == 0:
            from app.rag.ingestion import seed_default_knowledge_base

            logger.info("AUTO_BOOTSTRAP_DEMO: Indexing curated public environmental RAG knowledge base...")
            seed_default_knowledge_base(db)

        model_count = int(db.scalar(select(func.count(MLModel.id))) or 0)
        if model_count == 0:
            from app.ml.forecast_10day import train_all_supported_pollutants_for_city
            from app.models import JobStatus, ProcessingJob
            from app.services.jobs import execute_downscaling_job, execute_training_job

            cities = list(db.scalars(select(City).order_by(City.id.asc())).all())
            for city in cities:
                logger.info("AUTO_BOOTSTRAP_DEMO: Training 10-day forecasting models for %s...", city.name)
                train_all_supported_pollutants_for_city(db, city_id=city.id, pollutants=["NO2", "PM2.5", "PM10"])

            if cities:
                delhi = next((c for c in cities if "delhi" in c.name.lower()), cities[0])
                tr_job = ProcessingJob(
                    job_type="ml_training",
                    status=JobStatus.PENDING.value,
                    progress=0,
                    parameters={"city_id": delhi.id, "pollutant": "NO2", "include_forecasting": False},
                )
                db.add(tr_job)
                db.commit()
                db.refresh(tr_job)
                execute_training_job(tr_job.id)

                ds_job = ProcessingJob(
                    job_type="downscaling",
                    status=JobStatus.PENDING.value,
                    progress=0,
                    parameters={"city_id": delhi.id, "pollutant": "NO2", "grid_resolution": 500},
                )
                db.add(ds_job)
                db.commit()
                db.refresh(ds_job)
                execute_downscaling_job(ds_job.id)
            logger.info("AUTO_BOOTSTRAP_DEMO: Initial demo bootstrap complete.")
    except Exception as exc:
        logger.warning("AUTO_BOOTSTRAP_DEMO encountered a non-fatal error: %s", exc)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)
    # Ensure tables exist in local SQLite dev/test or ephemeral cloud deploys; PostgreSQL uses Alembic migrations
    if not settings.is_postgres:
        Base.metadata.create_all(bind=engine)
    if settings.AUTO_BOOTSTRAP_DEMO and settings.DEMO_MODE and settings.APP_ENV != "test":
        threading.Thread(target=_bootstrap_demo_background, name="geosense-demo-bootstrap", daemon=True).start()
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
        allow_origin_regex=settings.CORS_ORIGIN_REGEX or None,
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
