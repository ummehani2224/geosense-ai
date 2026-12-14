from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class DownscalingJobRequest(BaseModel):
    city_id: int
    pollutant: str = Field(default="NO2", max_length=32)
    target_date: str | None = None
    model_id: int | None = None
    grid_resolution: Literal[500, 100] = 500


class IngestionJobRequest(BaseModel):
    provider: Literal["gee", "openaq", "open_meteo", "cds", "osm", "sample"]
    city_id: int
    start_date: str | None = None
    end_date: str | None = None
    pollutant: str = "NO2"


class TrainingJobRequest(BaseModel):
    city_id: int
    pollutant: str = "NO2"
    model_types: list[str] = Field(
        default_factory=lambda: [
            "climatology_baseline",
            "satellite_only_linear",
            "idw_surface_baseline",
            "random_forest",
            "xgboost",
            "lightgbm",
        ]
    )
    include_forecasting: bool = True
    dataset_version: str | None = None


class ProcessingJobResponse(BaseModel):
    id: int
    job_type: str
    status: str
    progress: int
    parameters: dict[str, Any] | None = None
    error_message: str | None = None
    created_at: datetime
    completed_at: datetime | None = None

    model_config = {"from_attributes": True}


class MLModelResponse(BaseModel):
    id: int
    model_name: str
    model_type: str
    version: str
    artifact_uri: str
    dataset_version: str
    evaluation_metrics: dict[str, Any] | None = None
    feature_schema: dict[str, Any] | None = None
    training_date: datetime
    status: str

    model_config = {"from_attributes": True}


class PredictionResponse(BaseModel):
    id: int
    city_id: int
    model_id: int | None = None
    model_name: str | None = None
    model_version: str | None = None
    pollutant: str
    prediction_type: str
    issued_at: datetime
    valid_at: datetime
    grid_resolution: int
    raster_uri: str | None = None
    uncertainty_raster_uri: str | None = None
    metadata: dict[str, Any] | None = None
    tile_url_template: str | None = None


class HotspotResponse(BaseModel):
    id: int
    city_id: int
    prediction_id: int | None = None
    geometry: dict[str, Any]
    intensity: float
    persistence: float
    detected_at: datetime
    centroid: list[float] | None = None
    area_km2: float | None = None
    severity: str = "moderate"
    attribution_disclaimer: str = (
        "Spatial concentration cluster derived from estimated surface NO2; "
        "does not constitute validated facility-level source attribution."
    )


class AlertCreateRequest(BaseModel):
    city_id: int
    pollutant: str = Field(default="NO2", max_length=32)
    threshold: float = Field(gt=0, le=2000)
    enabled: bool = True


class AlertUpdateRequest(BaseModel):
    threshold: float | None = Field(default=None, gt=0, le=2000)
    enabled: bool | None = None


class AlertResponse(BaseModel):
    id: int
    user_id: int
    city_id: int
    city_name: str | None = None
    pollutant: str
    threshold: float
    enabled: bool
    created_at: datetime


class AlertEventResponse(BaseModel):
    id: int
    alert_id: int
    city_name: str | None = None
    pollutant: str | None = None
    threshold: float | None = None
    observed_value: float
    triggered_at: datetime
    delivery_status: str


class ReportCreateRequest(BaseModel):
    city_id: int
    report_type: Literal["daily_pdf", "weekly_pdf", "csv_export", "geojson_export", "geotiff_export"] = "daily_pdf"
    start_date: str | None = None
    end_date: str | None = None
    pollutant: str = "NO2"


class ReportResponse(BaseModel):
    id: int
    user_id: int | None = None
    city_id: int
    city_name: str | None = None
    report_type: str
    file_uri: str
    generated_at: datetime
    download_url: str


class AssistantChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    city_id: int | None = None
    pollutant: str = "NO2"
    history: list[dict[str, str]] = Field(default_factory=list)


class AssistantChatResponse(BaseModel):
    status: str
    reply: str
    citations: list[dict[str, Any]] = Field(default_factory=list)
    tools_used: list[str] = Field(default_factory=list)
    model: str | None = None
    disclaimer: str = (
        "GeoSense Copilot summarizes persisted observations, model artifacts, and platform documentation. "
        "It does not replace trained ML models or fabricate missing measurements."
    )
