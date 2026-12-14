from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class CityCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    state: str = Field(min_length=2, max_length=120)
    country: str = Field(default="India", max_length=120)
    timezone: str = Field(default="Asia/Kolkata", max_length=64)
    center_lon: float = Field(ge=-180, le=180)
    center_lat: float = Field(ge=-90, le=90)
    bbox: tuple[float, float, float, float] | None = None


class CityResponse(BaseModel):
    id: int
    name: str
    state: str
    country: str
    timezone: str
    center: dict[str, Any] | None = None
    boundary: dict[str, Any] | None = None
    bounds: list[float] | None = None
    station_count: int = 0
    is_primary_region: bool = False


class StationResponse(BaseModel):
    id: int
    external_id: str
    city_id: int
    name: str
    provider: str
    longitude: float | None = None
    latitude: float | None = None
    geometry: dict[str, Any] | None = None
    metadata: dict[str, Any] | None = None
    is_active: bool
    latest_no2_ug_m3: float | None = None
    latest_observed_at: datetime | None = None


class LocationSearchItem(BaseModel):
    entity_type: str
    id: int
    name: str
    subtitle: str
    longitude: float | None = None
    latitude: float | None = None
    city_id: int | None = None


class ObservationResponse(BaseModel):
    id: int
    station_id: int
    station_name: str | None = None
    pollutant: str
    concentration: float
    unit: str
    observed_at: datetime
    quality_flag: str
    source_id: int | None = None
    data_provenance: str = "observed"
    ingested_at: datetime


class AirQualitySummaryResponse(BaseModel):
    city_id: int
    city_name: str
    pollutant: str
    data_status: str
    data_provenance: str
    is_demonstration_data: bool
    latest_observed_at: datetime | None = None
    freshness_label: str
    observed_mean_ug_m3: float | None = None
    observed_min_ug_m3: float | None = None
    observed_max_ug_m3: float | None = None
    estimated_ground_mean_ug_m3: float | None = None
    latest_satellite_column_mol_m2: float | None = None
    satellite_observed_at: datetime | None = None
    monitoring_station_count: int = 0
    active_station_count: int = 0
    high_pollution_area_count: int = 0
    model_availability: str
    active_model_version: str | None = None
    forecast_available: bool = False
    forecast_24h_mean_ug_m3: float | None = None
    notes: list[str] = Field(default_factory=list)


class HistoryPoint(BaseModel):
    timestamp: datetime
    mean_ug_m3: float
    min_ug_m3: float
    max_ug_m3: float
    sample_count: int


class AirQualityHistoryResponse(BaseModel):
    city_id: int
    pollutant: str
    unit: str = "ug/m3"
    data_status: str
    is_demonstration_data: bool
    points: list[HistoryPoint]


class SatelliteAssetResponse(BaseModel):
    id: int
    city_id: int
    dataset_name: str
    pollutant: str
    observation_time: datetime
    raster_uri: str
    bounding_geometry: dict[str, Any] | None = None
    native_resolution_metadata: dict[str, Any] | None = None
    quality_metadata: dict[str, Any] | None = None
    unit: str = "mol/m2"
    physical_quantity: str = "tropospheric_NO2_column_number_density"


class WeatherObservationResponse(BaseModel):
    id: int
    city_id: int | None = None
    observed_at: datetime
    temperature: float | None = None
    humidity: float | None = None
    wind_speed: float | None = None
    wind_direction: float | None = None
    precipitation: float | None = None
    pressure: float | None = None
    boundary_layer_height: float | None = None


class WeatherForecastResponse(BaseModel):
    id: int
    city_id: int | None = None
    issued_at: datetime
    valid_at: datetime
    forecast_variables: dict[str, Any]
