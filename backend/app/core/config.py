from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    APP_NAME: str = "GeoSense AI"
    APP_ENV: Literal["development", "staging", "production", "test"] = "development"
    DEBUG: bool = True
    API_PREFIX: str = "/api/v1"

    DATABASE_URL: str = "sqlite:///./geosense_dev.db"
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"

    JWT_SECRET_KEY: str = "dev-only-insecure-secret-change-me-in-production-32bytes"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    COOKIE_SECURE: bool = False

    FRONTEND_URL: str = "http://localhost:5173"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    CORS_ORIGIN_REGEX: str = ""
    AUTO_BOOTSTRAP_DEMO: bool = False

    # External Providers (all optional for local demo boot)
    GEE_ENABLED: bool = False
    GEE_PROJECT_ID: str = ""
    GOOGLE_APPLICATION_CREDENTIALS: str = ""

    OPENAQ_ENABLED: bool = False
    OPENAQ_API_KEY: str = ""

    OPEN_METEO_ENABLED: bool = True
    OPEN_METEO_BASE_URL: str = "https://api.open-meteo.com/v1"
    OPEN_METEO_ARCHIVE_URL: str = "https://archive-api.open-meteo.com/v1"
    OPEN_METEO_API_KEY: str = ""

    CDS_ENABLED: bool = False
    CDS_API_URL: str = "https://cds.climate.copernicus.eu/api"
    CDS_API_KEY: str = ""

    GROQ_ENABLED: bool = False
    GROQ_API_KEY: str = ""
    GROQ_BASE_URL: str = "https://api.groq.com/openai/v1"
    GROQ_MODEL: str = "llama-3.3-70b-versatile"

    # RAG & Vector Database
    EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    CHROMA_PERSIST_DIRECTORY: str = "../data/chroma"
    RAG_TOP_K: int = 6
    RAG_CHUNK_SIZE: int = 800
    RAG_CHUNK_OVERLAP: int = 120

    # Privacy & Health Preference Encryption (optional explicit Fernet key; derives deterministic key from JWT_SECRET_KEY if empty)
    HEALTH_DATA_ENCRYPTION_KEY: str = ""

    STORAGE_BACKEND: Literal["local", "s3"] = "local"
    LOCAL_STORAGE_PATH: str = "./storage"
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    AWS_REGION: str = ""
    AWS_S3_BUCKET: str = ""

    EMAIL_ENABLED: bool = False
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = ""

    MLFLOW_TRACKING_URI: str = ""
    MODEL_ARTIFACT_PATH: str = "../ml/artifacts"

    DEMO_MODE: bool = True
    LOG_LEVEL: str = "INFO"
    MAX_UPLOAD_MB: int = 25
    RATE_LIMIT_PER_MINUTE: int = 120

    @field_validator("API_PREFIX")
    @classmethod
    def ensure_leading_slash(cls, v: str) -> str:
        return v if v.startswith("/") else f"/{v}"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def is_postgres(self) -> bool:
        return self.DATABASE_URL.startswith("postgresql")

    @property
    def storage_root(self) -> Path:
        path = Path(self.LOCAL_STORAGE_PATH).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def artifact_root(self) -> Path:
        path = Path(self.MODEL_ARTIFACT_PATH).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def chroma_root(self) -> Path:
        path = Path(self.CHROMA_PERSIST_DIRECTORY).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def groq_available(self) -> bool:
        return bool(self.GROQ_API_KEY and (self.GROQ_ENABLED or bool(self.GROQ_API_KEY.strip())))

    def get_configuration_status(self) -> dict[str, Any]:
        """Return safe configuration validation without ever exposing secret values."""
        warnings: list[str] = []
        if self.APP_ENV == "production" and (
            "CHANGE_ME" in self.JWT_SECRET_KEY or "dev-only" in self.JWT_SECRET_KEY or len(self.JWT_SECRET_KEY) < 32
        ):
            warnings.append("JWT_SECRET_KEY must be replaced with a strong >=32-char secret in production.")
        if not self.is_postgres:
            warnings.append("Using SQLite local fallback instead of PostgreSQL+PostGIS.")

        def provider_state(enabled: bool, has_creds: bool, missing: list[str]) -> dict[str, Any]:
            if not enabled:
                return {"status": "not_configured", "enabled": False, "missing_fields": missing}
            if not has_creds:
                return {"status": "not_configured", "enabled": True, "missing_fields": missing}
            return {"status": "configured", "enabled": True, "missing_fields": []}

        gee_missing = [
            k
            for k, v in [
                ("GEE_PROJECT_ID", self.GEE_PROJECT_ID),
                ("GOOGLE_APPLICATION_CREDENTIALS", self.GOOGLE_APPLICATION_CREDENTIALS),
            ]
            if not v
        ]
        openaq_missing = [] if self.OPENAQ_API_KEY else ["OPENAQ_API_KEY"]
        cds_missing = [] if self.CDS_API_KEY else ["CDS_API_KEY"]
        groq_missing = [] if self.GROQ_API_KEY else ["GROQ_API_KEY"]
        s3_missing = [
            k
            for k, v in [
                ("AWS_ACCESS_KEY_ID", self.AWS_ACCESS_KEY_ID),
                ("AWS_SECRET_ACCESS_KEY", self.AWS_SECRET_ACCESS_KEY),
                ("AWS_S3_BUCKET", self.AWS_S3_BUCKET),
            ]
            if not v
        ]
        smtp_missing = [
            k
            for k, v in [
                ("SMTP_HOST", self.SMTP_HOST),
                ("SMTP_FROM_EMAIL", self.SMTP_FROM_EMAIL),
            ]
            if not v
        ]

        return {
            "app_name": self.APP_NAME,
            "environment": self.APP_ENV,
            "demo_mode": self.DEMO_MODE,
            "database_backend": "postgresql+postgis" if self.is_postgres else "sqlite_local_fallback",
            "storage_backend": self.STORAGE_BACKEND,
            "warnings": warnings,
            "services": {
                "google_earth_engine": provider_state(
                    self.GEE_ENABLED,
                    bool(self.GEE_PROJECT_ID),
                    gee_missing,
                ),
                "openaq": provider_state(self.OPENAQ_ENABLED, bool(self.OPENAQ_API_KEY), openaq_missing),
                "open_meteo": {
                    "status": "configured" if self.OPEN_METEO_ENABLED else "not_configured",
                    "enabled": self.OPEN_METEO_ENABLED,
                    "missing_fields": [],
                },
                "copernicus_cds": provider_state(self.CDS_ENABLED, bool(self.CDS_API_KEY), cds_missing),
                "cpcb_csv_import": {
                    "status": "available",
                    "enabled": True,
                    "missing_fields": [],
                },
                "openstreetmap": {
                    "status": "available",
                    "enabled": True,
                    "missing_fields": [],
                },
                "geosense_copilot_groq": provider_state(
                    self.GROQ_ENABLED,
                    bool(self.GROQ_API_KEY),
                    groq_missing,
                ),
                "s3_storage": provider_state(
                    self.STORAGE_BACKEND == "s3",
                    len(s3_missing) == 0,
                    s3_missing,
                ),
                "email_notifications": provider_state(
                    self.EMAIL_ENABLED,
                    len(smtp_missing) == 0,
                    smtp_missing,
                ),
            },
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
