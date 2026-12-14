from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.cache import cache_service
from app.core.config import get_settings
from app.core.database import get_db
from app.models import City, Observation, SatelliteAsset, Station
from app.repositories.geo_repo import GeoRepository
from app.schemas.geo import (
    AirQualityHistoryResponse,
    AirQualitySummaryResponse,
    HistoryPoint,
    SatelliteAssetResponse,
    WeatherForecastResponse,
    WeatherObservationResponse,
)
from app.utils.geo import wkt_to_geojson

router = APIRouter(tags=["Environmental Data"])


def _parse_iso_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid ISO datetime format: '{value}'.",
        ) from exc


@router.get("/observations")
def list_observations(
    city_id: int | None = Query(default=None),
    station_id: int | None = Query(default=None),
    pollutant: str = Query(default="NO2"),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    start_dt = _parse_iso_dt(start_date)
    end_dt = _parse_iso_dt(end_date)
    items, total = GeoRepository(db).get_observations(
        city_id=city_id,
        station_id=station_id,
        pollutant=pollutant.upper(),
        start_time=start_dt,
        end_time=end_dt,
        limit=limit,
        offset=offset,
    )
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "pollutant": pollutant.upper(),
        "data_status": "available" if total > 0 else "no_data_for_selected_region",
        "items": items,
    }


@router.get("/air-quality/summary", response_model=AirQualitySummaryResponse)
def get_air_quality_summary(
    city_id: int = Query(...),
    pollutant: str = Query(default="NO2"),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> AirQualitySummaryResponse:
    city = db.get(City, city_id)
    if not city:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="City not found.")

    repo = GeoRepository(db)
    active_model = repo.get_active_model()
    model_version = active_model.version if active_model else "none"
    cache_key = cache_service.build_key(
        "aq_summary",
        city=city_id,
        pollutant=pollutant.upper(),
        start=start_date or "all",
        end=end_date or "all",
        model=model_version,
    )
    cached = cache_service.get_json(cache_key)
    if cached is not None:
        return AirQualitySummaryResponse(**cached)

    start_dt = _parse_iso_dt(start_date)
    end_dt = _parse_iso_dt(end_date)
    items, total = repo.get_observations(
        city_id=city_id,
        pollutant=pollutant.upper(),
        start_time=start_dt,
        end_time=end_dt,
        limit=2000,
    )
    stations = repo.list_stations(city_id=city_id, pollutant=pollutant.upper())
    active_stations = [s for s in stations if s["is_active"]]
    latest_sat = repo.get_latest_satellite_asset(city_id=city_id, pollutant=pollutant.upper())
    latest_pred = repo.get_latest_prediction(city_id=city_id, pollutant=pollutant.upper(), prediction_type="downscaling")
    latest_fcst = repo.get_latest_prediction(city_id=city_id, pollutant=pollutant.upper(), prediction_type="forecast")
    hotspot_count = repo.count_hotspots(city_id=city_id)

    is_demo = any(i["data_provenance"] == "demonstration_synthetic" for i in items) or (
        get_settings().DEMO_MODE and total > 0 and all(i["quality_flag"] == "synthetic_demo" for i in items)
    )
    notes: list[str] = []
    if is_demo:
        notes.append(
            "Demonstration Mode dataset active: sample values are explicitly labelled synthetic_demo and must not be cited as live CPCB/ESA sensor readings."
        )

    observed_mean = None
    observed_min = None
    observed_max = None
    latest_observed_at = None
    if items:
        vals = [i["concentration"] for i in items]
        observed_mean = round(sum(vals) / len(vals), 2)
        observed_min = round(min(vals), 2)
        observed_max = round(max(vals), 2)
        latest_observed_at = max(i["observed_at"] for i in items)
        age_hours = (
            datetime.now(timezone.utc)
            - (latest_observed_at if latest_observed_at.tzinfo else latest_observed_at.replace(tzinfo=timezone.utc))
        ).total_seconds() / 3600.0
        if age_hours <= 6:
            freshness_label = "Recent (<6h)"
        elif age_hours <= 48:
            freshness_label = f"Updated {int(age_hours)}h ago"
        else:
            freshness_label = f"Historical archive ({latest_observed_at.strftime('%Y-%m-%d')})"
    else:
        freshness_label = "No observations ingested"
        notes.append("No ground monitoring observations found for the selected city, pollutant, and date window.")

    estimated_ground_mean = None
    if latest_pred and latest_pred.prediction_metadata:
        estimated_ground_mean = latest_pred.prediction_metadata.get("mean_ug_m3")

    sat_col_mean = None
    if latest_sat and latest_sat.quality_metadata:
        sat_col_mean = latest_sat.quality_metadata.get("mean_tropospheric_no2_mol_m2")

    forecast_24h_mean = None
    if latest_fcst and latest_fcst.prediction_metadata:
        horizons = latest_fcst.prediction_metadata.get("horizons", {})
        if isinstance(horizons, dict) and "24h" in horizons:
            forecast_24h_mean = horizons["24h"].get("mean_ug_m3")

    response = AirQualitySummaryResponse(
        city_id=city.id,
        city_name=city.name,
        pollutant=pollutant.upper(),
        data_status="available" if total > 0 else "no_data_for_selected_region",
        data_provenance="demonstration_synthetic" if is_demo else ("observed" if total > 0 else "unavailable"),
        is_demonstration_data=is_demo,
        latest_observed_at=latest_observed_at,
        freshness_label=freshness_label,
        observed_mean_ug_m3=observed_mean,
        observed_min_ug_m3=observed_min,
        observed_max_ug_m3=observed_max,
        estimated_ground_mean_ug_m3=estimated_ground_mean,
        latest_satellite_column_mol_m2=sat_col_mean,
        satellite_observed_at=latest_sat.observation_time if latest_sat else None,
        monitoring_station_count=len(stations),
        active_station_count=len(active_stations),
        high_pollution_area_count=hotspot_count,
        model_availability="available" if active_model else "model_not_trained",
        active_model_version=active_model.version if active_model else None,
        forecast_available=latest_fcst is not None,
        forecast_24h_mean_ug_m3=forecast_24h_mean,
        notes=notes,
    )
    cache_service.set_json(cache_key, response.model_dump(mode="json"), ttl_seconds=90)
    return response


@router.get("/air-quality/history", response_model=AirQualityHistoryResponse)
def get_air_quality_history(
    city_id: int = Query(...),
    pollutant: str = Query(default="NO2"),
    station_id: int | None = Query(default=None),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> AirQualityHistoryResponse:
    start_dt = _parse_iso_dt(start_date)
    end_dt = _parse_iso_dt(end_date)
    items, _ = GeoRepository(db).get_observations(
        city_id=city_id,
        station_id=station_id,
        pollutant=pollutant.upper(),
        start_time=start_dt,
        end_time=end_dt,
        limit=2000,
    )
    if not items:
        return AirQualityHistoryResponse(
            city_id=city_id,
            pollutant=pollutant.upper(),
            data_status="no_data_for_selected_region",
            is_demonstration_data=False,
            points=[],
        )

    is_demo = any(i["data_provenance"] == "demonstration_synthetic" for i in items)
    buckets: dict[datetime, list[float]] = defaultdict(list)
    for item in items:
        ts = item["observed_at"]
        day_bucket = ts.replace(minute=0, second=0, microsecond=0)
        buckets[day_bucket].append(item["concentration"])

    points = [
        HistoryPoint(
            timestamp=ts,
            mean_ug_m3=round(sum(vals) / len(vals), 2),
            min_ug_m3=round(min(vals), 2),
            max_ug_m3=round(max(vals), 2),
            sample_count=len(vals),
        )
        for ts, vals in sorted(buckets.items(), key=lambda kv: kv[0])
    ]
    return AirQualityHistoryResponse(
        city_id=city_id,
        pollutant=pollutant.upper(),
        data_status="available",
        is_demonstration_data=is_demo,
        points=points,
    )


@router.get("/satellite/assets", response_model=list[SatelliteAssetResponse])
def list_satellite_assets(
    city_id: int = Query(...),
    pollutant: str = Query(default="NO2"),
    db: Session = Depends(get_db),
) -> list[SatelliteAssetResponse]:
    assets = db.scalars(
        select(SatelliteAsset)
        .where(SatelliteAsset.city_id == city_id, SatelliteAsset.pollutant == pollutant.upper())
        .order_by(SatelliteAsset.observation_time.desc())
        .limit(50)
    ).all()
    return [
        SatelliteAssetResponse(
            id=a.id,
            city_id=a.city_id,
            dataset_name=a.dataset_name,
            pollutant=a.pollutant,
            observation_time=a.observation_time,
            raster_uri=a.raster_uri,
            bounding_geometry=wkt_to_geojson(a.bounding_geometry),
            native_resolution_metadata=a.native_resolution_metadata,
            quality_metadata=a.quality_metadata,
        )
        for a in assets
    ]


@router.get("/weather", response_model=list[WeatherObservationResponse])
def get_weather(
    city_id: int = Query(...),
    limit: int = Query(default=48, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[WeatherObservationResponse]:
    rows = GeoRepository(db).list_weather_observations(city_id=city_id, limit=limit)
    return [
        WeatherObservationResponse(
            id=r.id,
            city_id=r.city_id,
            observed_at=r.observed_at,
            temperature=r.temperature,
            humidity=r.humidity,
            wind_speed=r.wind_speed,
            wind_direction=r.wind_direction,
            precipitation=r.precipitation,
            pressure=r.pressure,
            boundary_layer_height=r.boundary_layer_height,
        )
        for r in rows
    ]


@router.get("/weather/forecast", response_model=list[WeatherForecastResponse])
def get_weather_forecast(
    city_id: int = Query(...),
    limit: int = Query(default=72, ge=1, le=168),
    db: Session = Depends(get_db),
) -> list[WeatherForecastResponse]:
    rows = GeoRepository(db).list_weather_forecasts(city_id=city_id, limit=limit)
    return [
        WeatherForecastResponse(
            id=r.id,
            city_id=r.city_id,
            issued_at=r.issued_at,
            valid_at=r.valid_at,
            forecast_variables=r.forecast_variables,
        )
        for r in rows
    ]
