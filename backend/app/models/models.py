from datetime import datetime, timezone
from enum import Enum
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, SpatialGeometry


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UserRole(str, Enum):
    VIEWER = "viewer"
    RESEARCHER = "researcher"
    ANALYST = "environmental_analyst"
    ADMIN = "administrator"


class JobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(50), default=UserRole.VIEWER.value, nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    alerts: Mapped[list["Alert"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    reports: Mapped[list["Report"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class DataSource(Base):
    __tablename__ = "data_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    provider: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    dataset_name: Mapped[str] = mapped_column(String(200), nullable=False)
    license: Mapped[str] = mapped_column(String(255), nullable=False, default="See provider terms")
    attribution: Mapped[str] = mapped_column(Text, nullable=False)
    last_successful_sync: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="not_configured", index=True)

    __table_args__ = (UniqueConstraint("provider", "dataset_name", name="uq_data_sources_provider_dataset"),)


class City(Base):
    __tablename__ = "cities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    state: Mapped[str] = mapped_column(String(120), nullable=False)
    country: Mapped[str] = mapped_column(String(120), nullable=False, default="India")
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Kolkata")
    boundary_geometry: Mapped[str | None] = mapped_column(SpatialGeometry("POLYGON", 4326), nullable=True)
    center_geometry: Mapped[str | None] = mapped_column(SpatialGeometry("POINT", 4326), nullable=True)

    stations: Mapped[list["Station"]] = relationship(back_populates="city", cascade="all, delete-orphan")
    satellite_assets: Mapped[list["SatelliteAsset"]] = relationship(back_populates="city", cascade="all, delete-orphan")
    predictions: Mapped[list["Prediction"]] = relationship(back_populates="city", cascade="all, delete-orphan")
    hotspots: Mapped[list["Hotspot"]] = relationship(back_populates="city", cascade="all, delete-orphan")

    __table_args__ = (UniqueConstraint("name", "state", "country", name="uq_cities_name_state_country"),)


class Station(Base):
    __tablename__ = "stations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    external_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    city_id: Mapped[int] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    location_geometry: Mapped[str] = mapped_column(SpatialGeometry("POINT", 4326), nullable=False)
    provider: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    station_metadata: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSON, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    city: Mapped["City"] = relationship(back_populates="stations")
    observations: Mapped[list["Observation"]] = relationship(back_populates="station", cascade="all, delete-orphan")

    __table_args__ = (UniqueConstraint("external_id", "provider", name="uq_stations_external_provider"),)


class Observation(Base):
    __tablename__ = "observations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id", ondelete="CASCADE"), nullable=False, index=True)
    pollutant: Mapped[str] = mapped_column(String(32), nullable=False, default="NO2", index=True)
    concentration: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False, default="ug/m3")
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    quality_flag: Mapped[str] = mapped_column(String(40), nullable=False, default="valid", index=True)
    source_id: Mapped[int | None] = mapped_column(ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True)
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    station: Mapped["Station"] = relationship(back_populates="observations")
    source: Mapped["DataSource | None"] = relationship()

    __table_args__ = (
        UniqueConstraint("station_id", "pollutant", "observed_at", name="uq_observations_station_pollutant_time"),
        Index("ix_observations_pollutant_observed_at", "pollutant", "observed_at"),
    )


class SatelliteAsset(Base):
    __tablename__ = "satellite_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    city_id: Mapped[int] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True)
    dataset_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    pollutant: Mapped[str] = mapped_column(String(32), nullable=False, default="NO2", index=True)
    observation_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    raster_uri: Mapped[str] = mapped_column(String(500), nullable=False)
    bounding_geometry: Mapped[str | None] = mapped_column(SpatialGeometry("POLYGON", 4326), nullable=True)
    native_resolution_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    quality_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    source_id: Mapped[int | None] = mapped_column(ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True)

    city: Mapped["City"] = relationship(back_populates="satellite_assets")
    source: Mapped["DataSource | None"] = relationship()

    __table_args__ = (
        Index("ix_satellite_assets_city_time", "city_id", "observation_time"),
    )


class WeatherObservation(Base):
    __tablename__ = "weather_observations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    city_id: Mapped[int | None] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"), nullable=True, index=True)
    location_geometry: Mapped[str] = mapped_column(SpatialGeometry("POINT", 4326), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    temperature: Mapped[float | None] = mapped_column(Float, nullable=True)
    humidity: Mapped[float | None] = mapped_column(Float, nullable=True)
    wind_speed: Mapped[float | None] = mapped_column(Float, nullable=True)
    wind_direction: Mapped[float | None] = mapped_column(Float, nullable=True)
    precipitation: Mapped[float | None] = mapped_column(Float, nullable=True)
    pressure: Mapped[float | None] = mapped_column(Float, nullable=True)
    boundary_layer_height: Mapped[float | None] = mapped_column(Float, nullable=True)
    source_id: Mapped[int | None] = mapped_column(ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True)

    source: Mapped["DataSource | None"] = relationship()

    __table_args__ = (
        Index("ix_weather_obs_city_time", "city_id", "observed_at"),
    )


class WeatherForecast(Base):
    __tablename__ = "weather_forecasts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    city_id: Mapped[int | None] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"), nullable=True, index=True)
    location_geometry: Mapped[str] = mapped_column(SpatialGeometry("POINT", 4326), nullable=False)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    valid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    forecast_variables: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    source_id: Mapped[int | None] = mapped_column(ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True)

    source: Mapped["DataSource | None"] = relationship()

    __table_args__ = (
        Index("ix_weather_fcst_city_valid", "city_id", "valid_at"),
    )


class MLModel(Base):
    __tablename__ = "ml_models"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    model_name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    model_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    artifact_uri: Mapped[str] = mapped_column(String(500), nullable=False)
    dataset_version: Mapped[str] = mapped_column(String(120), nullable=False)
    evaluation_metrics: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    feature_schema: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    training_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="ready", index=True)

    predictions: Mapped[list["Prediction"]] = relationship(back_populates="model")

    __table_args__ = (UniqueConstraint("model_name", "version", name="uq_ml_models_name_version"),)


class Prediction(Base):
    __tablename__ = "predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    city_id: Mapped[int] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True)
    model_id: Mapped[int | None] = mapped_column(ForeignKey("ml_models.id", ondelete="SET NULL"), nullable=True, index=True)
    pollutant: Mapped[str] = mapped_column(String(32), nullable=False, default="NO2", index=True)
    prediction_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)  # downscaling | forecast
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    valid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    grid_resolution: Mapped[int] = mapped_column(Integer, nullable=False, default=500)
    raster_uri: Mapped[str | None] = mapped_column(String(500), nullable=True)
    uncertainty_raster_uri: Mapped[str | None] = mapped_column(String(500), nullable=True)
    prediction_metadata: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSON, nullable=True)

    city: Mapped["City"] = relationship(back_populates="predictions")
    model: Mapped["MLModel | None"] = relationship(back_populates="predictions")
    hotspots: Mapped[list["Hotspot"]] = relationship(back_populates="prediction", cascade="all, delete-orphan")


class Hotspot(Base):
    __tablename__ = "hotspots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    city_id: Mapped[int] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True)
    prediction_id: Mapped[int | None] = mapped_column(ForeignKey("predictions.id", ondelete="CASCADE"), nullable=True, index=True)
    geometry: Mapped[str] = mapped_column(SpatialGeometry("POLYGON", 4326), nullable=False)
    intensity: Mapped[float] = mapped_column(Float, nullable=False)
    persistence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    city: Mapped["City"] = relationship(back_populates="hotspots")
    prediction: Mapped["Prediction | None"] = relationship(back_populates="hotspots")


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    job_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=JobStatus.PENDING.value, index=True)
    progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    parameters: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    city_id: Mapped[int] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True)
    pollutant: Mapped[str] = mapped_column(String(32), nullable=False, default="NO2")
    threshold: Mapped[float] = mapped_column(Float, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    user: Mapped["User"] = relationship(back_populates="alerts")
    city: Mapped["City"] = relationship()
    events: Mapped[list["AlertEvent"]] = relationship(back_populates="alert", cascade="all, delete-orphan")


class AlertEvent(Base):
    __tablename__ = "alert_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id", ondelete="CASCADE"), nullable=False, index=True)
    observed_value: Mapped[float] = mapped_column(Float, nullable=False)
    triggered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    delivery_status: Mapped[str] = mapped_column(String(40), nullable=False, default="in_app_delivered")

    alert: Mapped["Alert"] = relationship(back_populates="events")


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    city_id: Mapped[int] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True)
    report_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    file_uri: Mapped[str] = mapped_column(String(500), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    user: Mapped["User | None"] = relationship(back_populates="reports")
    city: Mapped["City"] = relationship()


# ---------------------------------------------------------------------------
# Phase 2+ Upgrade Models: 10-Day Forecasting, RAG, Multi-Agent Reports,
# Health Preferences, Government Action Plans, Extended Alerts & Copilot
# ---------------------------------------------------------------------------


class UserHealthPreference(Base):
    __tablename__ = "user_health_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    age_group: Mapped[str | None] = mapped_column(String(40), nullable=True)
    preferred_city_id: Mapped[int | None] = mapped_column(
        ForeignKey("cities.id", ondelete="SET NULL"), nullable=True, index=True
    )
    preferred_locality: Mapped[str | None] = mapped_column(String(150), nullable=True)
    outdoor_activities: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    commute_pattern: Mapped[str | None] = mapped_column(String(80), nullable=True)
    exercise_preference: Mapped[str | None] = mapped_column(String(80), nullable=True)
    typical_outdoor_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Sensitive optional disclosures encrypted at rest (Fernet JSON blob)
    encrypted_sensitivity_payload: Mapped[str | None] = mapped_column(Text, nullable=True)
    llm_personalization_consent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user: Mapped["User"] = relationship()
    preferred_city: Mapped["City | None"] = relationship()


class ForecastRun(Base):
    __tablename__ = "forecast_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    city_id: Mapped[int] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True)
    pollutant: Mapped[str] = mapped_column(String(32), nullable=False, default="NO2", index=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    model_version: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    model_type: Mapped[str] = mapped_column(String(80), nullable=False)
    data_source: Mapped[str] = mapped_column(String(200), nullable=False)
    input_data_freshness: Mapped[str | None] = mapped_column(String(120), nullable=True)
    validation_status: Mapped[str] = mapped_column(String(50), nullable=False, default="validated")
    aqi_supported: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    aqi_unavailable_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    run_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    city: Mapped["City"] = relationship()
    values: Mapped[list["ForecastValue"]] = relationship(back_populates="run", cascade="all, delete-orphan")
    metrics: Mapped[list["ForecastModelMetric"]] = relationship(back_populates="run", cascade="all, delete-orphan")

    __table_args__ = (Index("ix_forecast_runs_city_pollutant_issued", "city_id", "pollutant", "issued_at"),)


class ForecastValue(Base):
    __tablename__ = "forecast_values"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("forecast_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    city_id: Mapped[int] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True)
    forecast_valid_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    horizon_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    pollutant: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    predicted_concentration: Mapped[float] = mapped_column(Float, nullable=False)
    lower_bound: Mapped[float] = mapped_column(Float, nullable=False)
    upper_bound: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False, default="ug/m3")
    aqi: Mapped[float | None] = mapped_column(Float, nullable=True)
    aqi_category: Mapped[str | None] = mapped_column(String(40), nullable=True)
    pollutant_sub_index: Mapped[float | None] = mapped_column(Float, nullable=True)
    weather_context: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    hourly_breakdown: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    precaution_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    run: Mapped["ForecastRun"] = relationship(back_populates="values")

    __table_args__ = (Index("ix_forecast_values_city_date", "city_id", "forecast_valid_date"),)


class ForecastModelMetric(Base):
    __tablename__ = "forecast_model_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    run_id: Mapped[int | None] = mapped_column(
        ForeignKey("forecast_runs.id", ondelete="CASCADE"), nullable=True, index=True
    )
    city_id: Mapped[int] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True)
    pollutant: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    model_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    model_version: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    mae: Mapped[float] = mapped_column(Float, nullable=False)
    rmse: Mapped[float] = mapped_column(Float, nullable=False)
    r2: Mapped[float] = mapped_column(Float, nullable=False)
    mbe: Mapped[float] = mapped_column(Float, nullable=False)
    interval_coverage: Mapped[float | None] = mapped_column(Float, nullable=True)
    backtest_folds: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_selected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    run: Mapped["ForecastRun | None"] = relationship(back_populates="metrics")


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False, index=True)
    organization: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    publication_date: Mapped[str | None] = mapped_column(String(40), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    jurisdiction: Mapped[str] = mapped_column(String(100), nullable=False, default="Global", index=True)
    category: Mapped[str] = mapped_column(String(80), nullable=False, default="research_paper", index=True)
    file_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    mime_type: Mapped[str] = mapped_column(String(80), nullable=False, default="text/markdown")
    content_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="indexed", index=True)
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    active_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    last_indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    versions: Mapped[list["KnowledgeDocumentVersion"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class KnowledgeDocumentVersion(Base):
    __tablename__ = "knowledge_document_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    embedding_model: Mapped[str] = mapped_column(String(160), nullable=False)
    chunk_size: Mapped[int] = mapped_column(Integer, nullable=False, default=800)
    chunk_overlap: Mapped[int] = mapped_column(Integer, nullable=False, default=120)
    indexed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    document: Mapped["KnowledgeDocument"] = relationship(back_populates="versions")


class AIReport(Base):
    __tablename__ = "ai_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    city_id: Mapped[int] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True)
    report_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)  # personal | government | comprehensive
    pollutant: Mapped[str] = mapped_column(String(32), nullable=False, default="NO2")
    observation_date: Mapped[str | None] = mapped_column(String(40), nullable=True)
    forecast_horizon_days: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="completed", index=True)
    title: Mapped[str] = mapped_column(String(260), nullable=False)
    file_uri: Mapped[str | None] = mapped_column(String(500), nullable=True)
    model_version: Mapped[str | None] = mapped_column(String(100), nullable=True)
    forecast_issue_timestamp: Mapped[str | None] = mapped_column(String(64), nullable=True)
    llm_status: Mapped[str] = mapped_column(String(50), nullable=False, default="not_configured")
    generation_latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    report_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    city: Mapped["City"] = relationship()
    sections: Mapped[list["AIReportSection"]] = relationship(back_populates="report", cascade="all, delete-orphan")
    citations: Mapped[list["AIReportCitation"]] = relationship(back_populates="report", cascade="all, delete-orphan")
    agent_logs: Mapped[list["AgentExecutionLog"]] = relationship(back_populates="report", cascade="all, delete-orphan")


class AIReportSection(Base):
    __tablename__ = "ai_report_sections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("ai_reports.id", ondelete="CASCADE"), nullable=False, index=True)
    section_code: Mapped[str] = mapped_column(String(8), nullable=False, index=True)  # A..L
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    content_markdown: Mapped[str] = mapped_column(Text, nullable=False)
    structured_data: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="completed")
    agent_name: Mapped[str] = mapped_column(String(80), nullable=False, default="master_report_agent")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    report: Mapped["AIReport"] = relationship(back_populates="sections")

    __table_args__ = (UniqueConstraint("report_id", "section_code", name="uq_ai_report_sections_report_code"),)


class AIReportCitation(Base):
    __tablename__ = "ai_report_citations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("ai_reports.id", ondelete="CASCADE"), nullable=False, index=True)
    citation_number: Mapped[int] = mapped_column(Integer, nullable=False)
    document_id: Mapped[int | None] = mapped_column(
        ForeignKey("knowledge_documents.id", ondelete="SET NULL"), nullable=True
    )
    document_title: Mapped[str] = mapped_column(String(300), nullable=False)
    organization: Mapped[str] = mapped_column(String(200), nullable=False)
    publication_date: Mapped[str | None] = mapped_column(String(40), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    page_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    section_heading: Mapped[str | None] = mapped_column(String(240), nullable=True)
    snippet: Mapped[str | None] = mapped_column(Text, nullable=True)

    report: Mapped["AIReport"] = relationship(back_populates="citations")


class AgentExecutionLog(Base):
    __tablename__ = "agent_execution_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    report_id: Mapped[int | None] = mapped_column(
        ForeignKey("ai_reports.id", ondelete="CASCADE"), nullable=True, index=True
    )
    workflow_run_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    agent_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="completed")
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    input_summary: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    output_summary: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    report: Mapped["AIReport | None"] = relationship(back_populates="agent_logs")


class MitigationActionPlan(Base):
    __tablename__ = "mitigation_action_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    city_id: Mapped[int] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    forecast_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("forecast_runs.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="draft", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    city: Mapped["City"] = relationship()
    recommendations: Mapped[list["PolicyRecommendation"]] = relationship(
        back_populates="action_plan", cascade="all, delete-orphan"
    )


class PolicyRecommendation(Base):
    __tablename__ = "policy_recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    city_id: Mapped[int] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True)
    action_plan_id: Mapped[int | None] = mapped_column(
        ForeignKey("mitigation_action_plans.id", ondelete="CASCADE"), nullable=True, index=True
    )
    report_id: Mapped[int | None] = mapped_column(
        ForeignKey("ai_reports.id", ondelete="SET NULL"), nullable=True, index=True
    )
    category: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    horizon_tier: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # immediate|short_term|medium_term|long_term
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)
    problem_addressed: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_evidence: Mapped[str] = mapped_column(Text, nullable=False)
    responsible_authority: Mapped[str] = mapped_column(String(200), nullable=False)
    priority_level: Mapped[str] = mapped_column(String(32), nullable=False, default="high", index=True)
    timeframe: Mapped[str] = mapped_column(String(80), nullable=False)
    performance_indicator: Mapped[str] = mapped_column(Text, nullable=False)
    citations: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    limitations: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="proposed", index=True)  # proposed|planned|in_progress|completed
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    city: Mapped["City"] = relationship()
    action_plan: Mapped["MitigationActionPlan | None"] = relationship(back_populates="recommendations")


class NotificationPreference(Base):
    __tablename__ = "notification_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    forecast_alerts_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    aqi_threshold: Mapped[int] = mapped_column(Integer, default=200, nullable=False)
    pollutant_thresholds: Mapped[dict[str, float] | None] = mapped_column(JSON, nullable=True)
    high_pollution_day_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    forecast_shift_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    freshness_alert_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    personal_precaution_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    email_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    cooldown_hours: Mapped[int] = mapped_column(Integer, default=6, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class EnvironmentalAlert(Base):
    __tablename__ = "environmental_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    city_id: Mapped[int] = mapped_column(ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True)
    alert_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(32), nullable=False, default="moderate", index=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    pollutant: Mapped[str | None] = mapped_column(String(32), nullable=True)
    predicted_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    aqi_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    forecast_issue_time: Mapped[str | None] = mapped_column(String(64), nullable=True)
    uncertainty_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    dedup_key: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    delivery_status: Mapped[str] = mapped_column(String(40), nullable=False, default="in_app_delivered")
    triggered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class CopilotConversation(Base):
    __tablename__ = "copilot_conversations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    city_id: Mapped[int | None] = mapped_column(ForeignKey("cities.id", ondelete="SET NULL"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False, default="Environmental Intelligence Session")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False, index=True)

    messages: Mapped[list["CopilotMessage"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="CopilotMessage.created_at"
    )


class CopilotMessage(Base):
    __tablename__ = "copilot_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("copilot_conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(24), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    route_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    citations: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    tools_used: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    model_used: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="available")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    conversation: Mapped["CopilotConversation"] = relationship(back_populates="messages")
