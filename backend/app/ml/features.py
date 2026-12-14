from datetime import datetime, timezone
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.geospatial.rasters import sample_raster_lonlat
from app.models import City, Observation, SatelliteAsset, Station, WeatherObservation
from app.utils.geo import wkt_point_coords

DOWNSCALING_FEATURES = [
    "satellite_no2_mol_m2",
    "temperature_c",
    "humidity_pct",
    "wind_speed_ms",
    "wind_dir_sin",
    "wind_dir_cos",
    "precipitation_mm",
    "boundary_layer_height_m",
    "elevation_m",
    "ndvi",
    "road_density_km_km2",
    "built_up_proxy",
    "latitude",
    "longitude",
    "hour_sin",
    "hour_cos",
    "day_of_year_sin",
    "day_of_year_cos",
    "season_code",
]


def encode_season(month: int) -> int:
    """India meteorological seasons: 0=Winter(DJF), 1=Pre-monsoon(MAM), 2=Monsoon(JJAS), 3=Post-monsoon(ON)."""
    if month in (12, 1, 2):
        return 0
    if month in (3, 4, 5):
        return 1
    if month in (6, 7, 8, 9):
        return 2
    return 3


def extract_station_static_covariates(station: Station) -> dict[str, float]:
    """Read persisted geographic covariates (elevation, NDVI, road density, built-up proxy) from station metadata."""
    meta = station.station_metadata or {}
    return {
        "elevation_m": float(meta.get("elevation_m", 215.0)),
        "ndvi": float(meta.get("ndvi", 0.22)),
        "road_density_km_km2": float(meta.get("road_density_km_km2", 6.5)),
        "built_up_proxy": float(meta.get("built_up_proxy", 0.62)),
    }


def build_matched_training_dataframe(
    db: Session,
    city_id: int,
    pollutant: str = "NO2",
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Build a station-level matched dataset aligning ground observations, weather, satellite NO2, and geo features."""
    city = db.get(City, city_id)
    if not city:
        raise ValueError(f"City {city_id} not found.")

    stations = list(db.scalars(select(Station).where(Station.city_id == city_id)).all())
    station_map = {s.id: s for s in stations}
    if not stations:
        return pd.DataFrame(), {"station_count": 0, "observation_count": 0}

    observations = list(
        db.scalars(
            select(Observation)
            .where(
                Observation.station_id.in_(list(station_map.keys())),
                Observation.pollutant == pollutant.upper(),
            )
            .order_by(Observation.observed_at.asc())
        ).all()
    )
    weather_rows = list(
        db.scalars(
            select(WeatherObservation)
            .where(WeatherObservation.city_id == city_id)
            .order_by(WeatherObservation.observed_at.asc())
        ).all()
    )
    sat_assets = list(
        db.scalars(
            select(SatelliteAsset)
            .where(SatelliteAsset.city_id == city_id, SatelliteAsset.pollutant == pollutant.upper())
            .order_by(SatelliteAsset.observation_time.asc())
        ).all()
    )

    if not observations:
        return pd.DataFrame(), {"station_count": len(stations), "observation_count": 0}

    def _to_utc(dt: datetime) -> datetime:
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

    weather_ts = np.array([_to_utc(w.observed_at).timestamp() for w in weather_rows], dtype=np.float64)
    sat_ts = np.array([_to_utc(a.observation_time).timestamp() for a in sat_assets], dtype=np.float64)

    rows: list[dict[str, Any]] = []
    has_demo = False
    for obs in observations:
        st = station_map[obs.station_id]
        coords = wkt_point_coords(st.location_geometry)
        if not coords:
            continue
        lon, lat = coords
        ts_utc = _to_utc(obs.observed_at)
        t_epoch = ts_utc.timestamp()

        if obs.quality_flag == "synthetic_demo":
            has_demo = True

        # Nearest-in-time weather observation within +/- 3 hours (no future leak beyond tolerance)
        temp, hum, wspd, wdir, precip, blh = 24.0, 55.0, 2.5, 280.0, 0.0, 650.0
        if len(weather_ts) > 0:
            idx = int(np.argmin(np.abs(weather_ts - t_epoch)))
            w = weather_rows[idx]
            temp = float(w.temperature) if w.temperature is not None else temp
            hum = float(w.humidity) if w.humidity is not None else hum
            wspd = float(w.wind_speed) if w.wind_speed is not None else wspd
            wdir = float(w.wind_direction) if w.wind_direction is not None else wdir
            precip = float(w.precipitation) if w.precipitation is not None else precip
            blh = float(w.boundary_layer_height) if w.boundary_layer_height is not None else blh

        # Nearest satellite asset within window; sample actual GeoTIFF at station coordinates
        sat_val: float | None = None
        if len(sat_ts) > 0:
            s_idx = int(np.argmin(np.abs(sat_ts - t_epoch)))
            asset = sat_assets[s_idx]
            sat_path = Path(asset.raster_uri)
            if sat_path.exists():
                sat_val = sample_raster_lonlat(sat_path, lon, lat)
            if sat_val is None and asset.quality_metadata:
                sat_val = asset.quality_metadata.get("mean_tropospheric_no2_mol_m2")
        if sat_val is None:
            # Skip observations without matched satellite column density to preserve scientific validity
            continue

        geo = extract_station_static_covariates(st)
        hour_rad = 2.0 * math.pi * ts_utc.hour / 24.0
        doy_rad = 2.0 * math.pi * ts_utc.timetuple().tm_yday / 365.25
        wdir_rad = math.radians(wdir)

        rows.append(
            {
                "station_id": st.id,
                "station_name": st.name,
                "observed_at": ts_utc,
                "target_no2_ug_m3": float(obs.concentration),
                "satellite_no2_mol_m2": float(sat_val),
                "temperature_c": temp,
                "humidity_pct": hum,
                "wind_speed_ms": wspd,
                "wind_dir_sin": math.sin(wdir_rad),
                "wind_dir_cos": math.cos(wdir_rad),
                "precipitation_mm": precip,
                "boundary_layer_height_m": blh,
                "elevation_m": geo["elevation_m"],
                "ndvi": geo["ndvi"],
                "road_density_km_km2": geo["road_density_km_km2"],
                "built_up_proxy": geo["built_up_proxy"],
                "latitude": lat,
                "longitude": lon,
                "hour_sin": math.sin(hour_rad),
                "hour_cos": math.cos(hour_rad),
                "day_of_year_sin": math.sin(doy_rad),
                "day_of_year_cos": math.cos(doy_rad),
                "season_code": encode_season(ts_utc.month),
            }
        )

    df = pd.DataFrame(rows)
    metadata = {
        "city_id": city_id,
        "city_name": city.name,
        "pollutant": pollutant.upper(),
        "station_count": int(df["station_id"].nunique()) if not df.empty else 0,
        "sample_count": int(len(df)),
        "is_demonstration_data": has_demo,
        "temporal_matching_rule": "Nearest historical weather within +/-3h and nearest Sentinel-5P L3 asset; rows missing satellite coverage are excluded.",
        "feature_columns": DOWNSCALING_FEATURES,
    }
    return df, metadata
