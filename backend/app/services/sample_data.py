from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.cache import cache_service
from app.core.config import get_settings
from app.core.security import hash_password
from app.geospatial.rasters import write_geotiff
from app.models import (
    Alert,
    City,
    DataSource,
    Observation,
    SatelliteAsset,
    Station,
    User,
    UserRole,
    WeatherForecast,
    WeatherObservation,
)
from app.utils.geo import bbox_to_polygon_wkt, point_to_wkt

DEMO_USERS = [
    ("Demo Researcher", "demo@geosense.ai", "DemoGeoSense#2026", UserRole.RESEARCHER.value),
    ("Platform Administrator", "admin@geosense.ai", "AdminGeoSense#2026", UserRole.ADMIN.value),
    ("Environmental Analyst", "analyst@geosense.ai", "AnalystGeoSense#2026", UserRole.ANALYST.value),
    ("Public Viewer", "viewer@geosense.ai", "ViewerGeoSense#2026", UserRole.VIEWER.value),
]

SAMPLE_CITIES: list[dict[str, Any]] = [
    {
        "name": "Delhi NCR",
        "state": "Delhi",
        "country": "India",
        "timezone": "Asia/Kolkata",
        "center": (77.2090, 28.6139),
        "bbox": (76.84, 28.40, 77.52, 28.88),
        "stations": [
            ("DL-ANV", "Anand Vihar", 77.3152, 28.6469, 212.0, 0.14, 11.4, 0.88),
            ("DL-ITO", "ITO Central Delhi", 77.2495, 28.6289, 214.0, 0.19, 10.6, 0.84),
            ("DL-RKP", "R.K. Puram", 77.1824, 28.5633, 224.0, 0.28, 7.8, 0.71),
            ("DL-PJB", "Punjabi Bagh", 77.1310, 28.6740, 216.0, 0.21, 9.2, 0.80),
            ("DL-DWK", "Dwarka Sector 8", 77.0719, 28.5710, 219.0, 0.26, 6.4, 0.63),
            ("DL-ROH", "Rohini North", 77.1199, 28.7325, 213.0, 0.23, 7.1, 0.69),
            ("DL-OKH", "Okhla Phase-2", 77.2713, 28.5308, 218.0, 0.17, 8.9, 0.79),
            ("DL-NOI", "Noida Sector 62", 77.3649, 28.6245, 206.0, 0.24, 8.2, 0.74),
        ],
    },
    {
        "name": "Bhopal",
        "state": "Madhya Pradesh",
        "country": "India",
        "timezone": "Asia/Kolkata",
        "center": (77.4126, 23.2599),
        "bbox": (77.28, 23.14, 77.56, 23.37),
        "stations": [
            ("BP-TTN", "T.T. Nagar Bhopal", 77.4005, 23.2336, 518.0, 0.31, 6.8, 0.66),
            ("BP-KLR", "Kolar Road Bhopal", 77.4190, 23.1765, 502.0, 0.39, 4.9, 0.48),
            ("BP-GVP", "Govindpura Industrial Area", 77.4602, 23.2572, 496.0, 0.20, 7.6, 0.74),
            ("BP-IDR", "Idgah Hills", 77.3860, 23.2740, 545.0, 0.36, 5.1, 0.52),
        ],
    },
]

DATA_SOURCE_CATALOG = [
    (
        "google_earth_engine",
        "COPERNICUS/S5P/OFFL/L3_NO2",
        "Copernicus Sentinel Data Terms (open access)",
        "ESA Copernicus Sentinel-5P TROPOMI tropospheric NO2 column density via Google Earth Engine",
        "not_configured",
    ),
    (
        "google_earth_engine",
        "COPERNICUS/S2_SR_HARMONIZED",
        "Copernicus Sentinel Data Terms (open access)",
        "ESA Copernicus Sentinel-2 Surface Reflectance (NDVI / land-cover covariates)",
        "not_configured",
    ),
    (
        "cpcb_csv",
        "CPCB Ground Monitoring Stations (CSV Import)",
        "CPCB India Public Environmental Data",
        "Central Pollution Control Board (CPCB), MoEFCC, Government of India",
        "available",
    ),
    (
        "openaq_v3",
        "OpenAQ v3 Global Ground Air Quality",
        "CC-BY 4.0 / provider-specific",
        "OpenAQ Community Air Quality Network (https://openaq.org)",
        "not_configured",
    ),
    (
        "open_meteo",
        "Open-Meteo Historical Reanalysis & Operational Forecast",
        "CC-BY 4.0",
        "Open-Meteo.com Weather API (ERA5 / NWP Forecast)",
        "configured",
    ),
    (
        "copernicus_cds",
        "ERA5-Land Meteorological Reanalysis",
        "Copernicus License",
        "Copernicus Climate Change Service (C3S) ERA5",
        "not_configured",
    ),
    (
        "openstreetmap",
        "OpenStreetMap Road & Built-Up Features",
        "ODbL 1.0",
        "© OpenStreetMap contributors",
        "available",
    ),
    (
        "geosense_demo",
        "GeoSense Local Demonstration Sample Dataset (Synthetic Demo)",
        "MIT (Educational Demonstration Fixture Only)",
        "Explicitly labelled synthetic demonstration dataset for offline local development — NOT real sensor measurements",
        "available",
    ),
]


def _generate_demo_satellite_raster(
    city_slug: str,
    bbox: tuple[float, float, float, float],
    stations: list[tuple[Any, ...]],
    day_index: int,
    storage_dir: Path,
) -> tuple[Path, float]:
    """Generate a coarse (~1.1 km / ~28x24) synthetic demo Sentinel-5P-format tropospheric NO2 GeoTIFF (mol/m2)."""
    min_lon, min_lat, max_lon, max_lat = bbox
    height, width = 24, 28
    lons = np.linspace(min_lon, max_lon, width)
    lats = np.linspace(max_lat, min_lat, height)
    xx, yy = np.meshgrid(lons, lats)

    # Smooth urban plume field in physically plausible tropospheric column units (mol/m2: ~6e-5 to 2.6e-4)
    field = np.full((height, width), 7.5e-5, dtype=np.float32)
    seasonal_wave = 1.0 + 0.14 * math.sin(2.0 * math.pi * day_index / 7.0)
    for _, _, slon, slat, _, _, road_d, built in stations:
        dist2 = (xx - slon) ** 2 + (yy - slat) ** 2
        amp = (3.5e-5 + 1.8e-6 * road_d + 2.2e-5 * built) * seasonal_wave
        field += (amp * np.exp(-dist2 / (2.0 * 0.085**2))).astype(np.float32)

    out_path = storage_dir / "samples" / f"{city_slug}_s5p_demo_day{day_index:02d}.tif"
    write_geotiff(
        out_path,
        field,
        bbox,
        tags={
            "dataset": "SYNTHETIC_DEMO_S5P_NO2",
            "unit": "mol/m2",
            "provenance": "demonstration_synthetic",
            "native_sensor_resolution": "3.5km x 5.5km (simulated coarse L3 grid)",
        },
    )
    return out_path, float(np.mean(field))


def seed_demonstration_data(db: Session, include_demo_users: bool = True) -> dict[str, Any]:
    """Idempotently seed demo users, data sources, Delhi NCR & Bhopal sample stations, observations, weather, and rasters."""
    settings = get_settings()
    storage_root = settings.storage_root

    users_created = 0
    if include_demo_users:
        for name, email, pwd, role in DEMO_USERS:
            existing = db.scalar(select(User).where(User.email == email))
            if not existing:
                db.add(User(name=name, email=email, password_hash=hash_password(pwd), role=role, is_active=True))
                users_created += 1

    # Seed Data Sources catalog
    source_map: dict[tuple[str, str], DataSource] = {}
    for provider, ds_name, lic, attr, status_val in DATA_SOURCE_CATALOG:
        src = db.scalar(
            select(DataSource).where(DataSource.provider == provider, DataSource.dataset_name == ds_name)
        )
        if not src:
            src = DataSource(
                provider=provider,
                dataset_name=ds_name,
                license=lic,
                attribution=attr,
                status=status_val,
                last_successful_sync=datetime.now(timezone.utc) if provider == "geosense_demo" else None,
            )
            db.add(src)
            db.flush()
        source_map[(provider, ds_name)] = src

    demo_source = source_map[("geosense_demo", "GeoSense Local Demonstration Sample Dataset (Synthetic Demo)")]
    demo_source.last_successful_sync = datetime.now(timezone.utc)

    cities_created = 0
    stations_created = 0
    obs_created = 0
    weather_created = 0
    forecasts_created = 0
    assets_created = 0

    rng = np.random.default_rng(20241734)
    now_utc = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    # 33 prior daily timestamps + 12 recent days of 6-hourly timestamps (45 days span for 10-day forecasting + 48 recent 6h steps for downscaling)
    prior_daily = [now_utc - timedelta(days=d) for d in reversed(range(12, 45))]
    recent_6h = [now_utc - timedelta(hours=6 * i) for i in reversed(range(48))]
    timestamps = prior_daily + recent_6h

    for c_spec in SAMPLE_CITIES:
        city = db.scalar(select(City).where(City.name == c_spec["name"], City.state == c_spec["state"]))
        if not city:
            city = City(
                name=c_spec["name"],
                state=c_spec["state"],
                country=c_spec["country"],
                timezone=c_spec["timezone"],
                center_geometry=point_to_wkt(*c_spec["center"]),
                boundary_geometry=bbox_to_polygon_wkt(*c_spec["bbox"]),
            )
            db.add(city)
            db.flush()
            cities_created += 1

        city_slug = c_spec["name"].lower().replace(" ", "_")
        is_delhi = "delhi" in city_slug

        station_objs: list[tuple[Station, tuple[Any, ...]]] = []
        for st_tuple in c_spec["stations"]:
            ext_id, st_name, lon, lat, elev, ndvi, road_d, built = st_tuple
            st = db.scalar(select(Station).where(Station.external_id == ext_id, Station.provider == "geosense_demo"))
            if not st:
                st = Station(
                    external_id=ext_id,
                    city_id=city.id,
                    name=st_name,
                    location_geometry=point_to_wkt(lon, lat),
                    provider="geosense_demo",
                    station_metadata={
                        "elevation_m": elev,
                        "ndvi": ndvi,
                        "road_density_km_km2": road_d,
                        "built_up_proxy": built,
                        "provenance": "demonstration_synthetic",
                        "note": "Coordinates approximate real monitoring locality; values are synthetic demo fixtures.",
                    },
                    is_active=True,
                )
                db.add(st)
                db.flush()
                stations_created += 1
            station_objs.append((st, st_tuple))

        # Weather observations for city
        existing_w_count = len(
            db.scalars(select(WeatherObservation.id).where(WeatherObservation.city_id == city.id).limit(1)).all()
        )
        weather_by_ts: dict[datetime, dict[str, float]] = {}
        for idx, ts in enumerate(timestamps):
            hour = ts.hour
            temp = (19.0 if is_delhi else 22.5) + 7.5 * math.sin((hour - 6) * math.pi / 12.0) + float(rng.normal(0, 0.8))
            hum = float(np.clip((62.0 if is_delhi else 52.0) - 16.0 * math.sin((hour - 6) * math.pi / 12.0) + rng.normal(0, 3.0), 22, 92))
            wspd = float(np.clip((2.1 if is_delhi else 3.1) + 0.9 * math.cos(idx / 5.0) + rng.normal(0, 0.35), 0.5, 9.0))
            wdir = float((285.0 + 35.0 * math.sin(idx / 6.0)) % 360.0)
            blh = float(np.clip((480.0 if is_delhi else 650.0) + 360.0 * max(0.0, math.sin((hour - 5) * math.pi / 12.0)) + rng.normal(0, 35), 180, 1600))
            precip = 0.0 if rng.random() > 0.08 else round(float(rng.uniform(0.2, 2.4)), 2)
            w_dict = {
                "temperature": round(temp, 2),
                "humidity": round(hum, 2),
                "wind_speed": round(wspd, 2),
                "wind_direction": round(wdir, 1),
                "precipitation": precip,
                "pressure": round(1013.2 + float(rng.normal(0, 2.0)), 1),
                "boundary_layer_height": round(blh, 1),
            }
            weather_by_ts[ts] = w_dict
            if existing_w_count == 0:
                db.add(
                    WeatherObservation(
                        city_id=city.id,
                        location_geometry=point_to_wkt(*c_spec["center"]),
                        observed_at=ts,
                        source_id=demo_source.id,
                        **w_dict,
                    )
                )
                weather_created += 1

        # Weather forecasts (next 10 days / 240h hourly for 10-day AQI forecasting)
        existing_f_count = len(
            db.scalars(select(WeatherForecast.id).where(WeatherForecast.city_id == city.id)).all()
        )
        if existing_f_count < 240:
            for h in range(existing_f_count + 1, 241):
                valid_at = now_utc + timedelta(hours=h)
                hr = valid_at.hour
                synoptic = 1.6 * math.sin(2.0 * math.pi * h / 120.0)
                db.add(
                    WeatherForecast(
                        city_id=city.id,
                        location_geometry=point_to_wkt(*c_spec["center"]),
                        issued_at=now_utc,
                        valid_at=valid_at,
                        forecast_variables={
                            "temperature": round((19.5 if is_delhi else 23.0) + synoptic + 7.0 * math.sin((hr - 6) * math.pi / 12.0), 2),
                            "humidity": round(float(np.clip(60.0 - 14.0 * math.sin((hr - 6) * math.pi / 12.0) - 3.0 * synoptic, 25, 92)), 1),
                            "wind_speed": round(max(0.7, (2.3 if is_delhi else 3.2) + 0.85 * math.cos(h / 18.0)), 2),
                            "wind_direction": round((290.0 + 30.0 * math.sin(h / 24.0)) % 360.0, 1),
                            "precipitation": 0.0 if (h % 67) != 0 else 1.4,
                            "pressure": round(1013.5 + 2.2 * math.cos(h / 36.0), 1),
                            "boundary_layer_height": round(max(210.0, 500.0 + 340.0 * max(0.0, math.sin((hr - 5) * math.pi / 12.0)) + 40.0 * math.cos(h / 24.0)), 1),
                            "provenance": "demonstration_synthetic",
                        },
                        source_id=demo_source.id,
                    )
                )
                forecasts_created += 1

        # Satellite daily assets (12 daily demo rasters)
        existing_sat_count = len(
            db.scalars(select(SatelliteAsset.id).where(SatelliteAsset.city_id == city.id).limit(1)).all()
        )
        sat_day_means: list[float] = []
        for day_idx in range(12):
            raster_path, sat_mean = _generate_demo_satellite_raster(
                city_slug, c_spec["bbox"], c_spec["stations"], day_idx, storage_root
            )
            sat_day_means.append(sat_mean)
            if existing_sat_count == 0:
                obs_t = now_utc - timedelta(days=11 - day_idx)
                db.add(
                    SatelliteAsset(
                        city_id=city.id,
                        dataset_name="COPERNICUS/S5P/OFFL/L3_NO2 (Synthetic Demo Fixture)",
                        pollutant="NO2",
                        observation_time=obs_t,
                        raster_uri=str(raster_path),
                        bounding_geometry=bbox_to_polygon_wkt(*c_spec["bbox"]),
                        native_resolution_metadata={
                            "sensor": "TROPOMI (simulated demonstration fixture)",
                            "native_footprint": "3.5 km x 5.5 km",
                            "l3_grid_spacing_m": 1113.2,
                            "unit": "mol/m2",
                            "is_demonstration_data": True,
                        },
                        quality_metadata={
                            "qa_filter": "cloud_fraction < 0.3",
                            "mean_tropospheric_no2_mol_m2": round(sat_mean, 7),
                            "provenance": "demonstration_synthetic",
                        },
                        source_id=demo_source.id,
                    )
                )
                assets_created += 1

        # Ground observations aligned physically with satellite column, road density, NDVI, BLH, and wind speed
        # Includes NO2 (primary) plus PM2.5 & PM10 (clearly tagged synthetic_demo) so official CPCB NAQI (>=3 pollutants incl. PM) can be demonstrated.
        for st, (_, _, lon, lat, elev, ndvi, road_d, built) in station_objs:
            existing_no2_times = set(
                db.scalars(
                    select(Observation.observed_at).where(Observation.station_id == st.id, Observation.pollutant == "NO2")
                ).all()
            )
            existing_pm25_times = set(
                db.scalars(
                    select(Observation.observed_at).where(Observation.station_id == st.id, Observation.pollutant == "PM2.5")
                ).all()
            )
            existing_pm10_times = set(
                db.scalars(
                    select(Observation.observed_at).where(Observation.station_id == st.id, Observation.pollutant == "PM10")
                ).all()
            )
            # Normalize timezone-naive SQLite datetimes for idempotent membership comparison
            def _norm_dt(dt: datetime) -> datetime:
                return dt.replace(tzinfo=None)

            no2_norm = {_norm_dt(t) for t in existing_no2_times}
            pm25_norm = {_norm_dt(t) for t in existing_pm25_times}
            pm10_norm = {_norm_dt(t) for t in existing_pm10_times}

            for idx, ts in enumerate(timestamps):
                w = weather_by_ts[ts]
                day_i = min(11, idx % 12)
                sat_factor = sat_day_means[day_i] * 220000.0  # scales ~1.4e-4 -> ~31
                rush_hour = 12.0 if ts.hour in (6, 18, 0) else -4.0
                base_region = 18.0 if is_delhi else 6.0
                synoptic_wave = 7.5 * math.sin(2.0 * math.pi * idx / 14.0)
                conc_no2 = (
                    base_region
                    + 0.72 * sat_factor
                    + 2.6 * road_d
                    + 18.0 * built
                    - 28.0 * ndvi
                    - 3.8 * w["wind_speed"]
                    - 0.018 * w["boundary_layer_height"]
                    + rush_hour
                    + 0.4 * synoptic_wave
                    + float(rng.normal(0, 3.2))
                )
                conc_no2 = round(float(np.clip(conc_no2, 8.0, 165.0)), 2)

                ts_key = _norm_dt(ts)
                if ts_key not in no2_norm:
                    db.add(
                        Observation(
                            station_id=st.id,
                            pollutant="NO2",
                            concentration=conc_no2,
                            unit="ug/m3",
                            observed_at=ts,
                            quality_flag="synthetic_demo",
                            source_id=demo_source.id,
                        )
                    )
                    no2_norm.add(ts_key)
                    obs_created += 1

                pm25_base = 76.0 if is_delhi else 38.0
                conc_pm25 = round(
                    float(
                        np.clip(
                            pm25_base
                            + 0.65 * conc_no2
                            + 18.0 * built
                            - 30.0 * ndvi
                            - 6.5 * w["wind_speed"]
                            - 0.03 * w["boundary_layer_height"]
                            + 1.4 * synoptic_wave
                            + float(rng.normal(0, 6.5)),
                            12.0,
                            320.0,
                        )
                    ),
                    2,
                )
                conc_pm10 = round(
                    float(
                        np.clip(
                            conc_pm25 * (1.72 if is_delhi else 1.62)
                            + 14.0 * road_d * 0.25
                            - 4.0 * w["precipitation"]
                            + float(rng.normal(0, 10.0)),
                            22.0,
                            490.0,
                        )
                    ),
                    2,
                )
                if ts_key not in pm25_norm:
                    db.add(
                        Observation(
                            station_id=st.id,
                            pollutant="PM2.5",
                            concentration=conc_pm25,
                            unit="ug/m3",
                            observed_at=ts,
                            quality_flag="synthetic_demo",
                            source_id=demo_source.id,
                        )
                    )
                    pm25_norm.add(ts_key)
                    obs_created += 1
                if ts_key not in pm10_norm:
                    db.add(
                        Observation(
                            station_id=st.id,
                            pollutant="PM10",
                            concentration=conc_pm10,
                            unit="ug/m3",
                            observed_at=ts,
                            quality_flag="synthetic_demo",
                            source_id=demo_source.id,
                        )
                    )
                    pm10_norm.add(ts_key)
                    obs_created += 1

    # Seed one default alert for demo researcher if none exists
    demo_user = db.scalar(select(User).where(User.email == "demo@geosense.ai"))
    delhi = db.scalar(select(City).where(City.name == "Delhi NCR"))
    if demo_user and delhi:
        has_alert = db.scalar(select(Alert.id).where(Alert.user_id == demo_user.id).limit(1))
        if not has_alert:
            db.add(Alert(user_id=demo_user.id, city_id=delhi.id, pollutant="NO2", threshold=65.0, enabled=True))

    db.commit()
    cache_service.flush_all()

    # Write sample dataset manifest documenting provenance
    manifest_dir = Path(__file__).resolve().parents[3] / "data" / "manifests"
    manifest_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "manifest_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "provenance": "demonstration_synthetic",
        "notice": (
            "This sample dataset is explicitly synthetic for local development and offline testing when external "
            "API keys (GEE, OpenAQ, CDS) or authorized CPCB CSV exports are not yet supplied."
        ),
        "regions": [c["name"] for c in SAMPLE_CITIES],
        "counts": {
            "cities_created": cities_created,
            "stations_created": stations_created,
            "observations_created": obs_created,
            "weather_observations_created": weather_created,
            "weather_forecasts_created": forecasts_created,
            "satellite_assets_created": assets_created,
        },
    }
    (manifest_dir / "demo_dataset_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
