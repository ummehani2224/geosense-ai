from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.cache import cache_service
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.ml.downscaling import (
    InsufficientTrainingDataError,
    run_fine_grid_inference,
    train_and_evaluate_downscaling_suite,
)
from app.ml.features import build_matched_training_dataframe, extract_station_static_covariates
from app.ml.forecasting import generate_multi_horizon_forecast, train_forecast_models
from app.ml.hotspots import detect_spatial_hotspots
from app.models import (
    City,
    Hotspot,
    JobStatus,
    MLModel,
    Observation,
    Prediction,
    ProcessingJob,
    SatelliteAsset,
    Station,
    WeatherForecast,
    WeatherObservation,
)
from app.repositories.geo_repo import GeoRepository
from app.utils.geo import wkt_bounds, wkt_point_coords


def _update_job(
    db: Session,
    job: ProcessingJob,
    *,
    status: str,
    progress: int,
    error_message: str | None = None,
    parameters_patch: dict[str, Any] | None = None,
) -> None:
    job.status = status
    job.progress = progress
    if error_message is not None:
        job.error_message = error_message
    if parameters_patch:
        merged = dict(job.parameters or {})
        merged.update(parameters_patch)
        job.parameters = merged
    if status in {JobStatus.COMPLETED.value, JobStatus.FAILED.value, JobStatus.CANCELLED.value}:
        job.completed_at = datetime.now(timezone.utc)
    db.commit()


def execute_training_job(job_id: int) -> None:
    """Train downscaling baselines/ensembles and optional multi-horizon forecaster, persisting MLModel rows."""
    db = SessionLocal()
    try:
        job = db.get(ProcessingJob, job_id)
        if not job:
            return
        params = job.parameters or {}
        city_id = int(params["city_id"])
        pollutant = str(params.get("pollutant", "NO2")).upper()
        model_types = params.get("model_types")
        include_forecasting = bool(params.get("include_forecasting", True))

        _update_job(db, job, status=JobStatus.RUNNING.value, progress=10)
        df, ds_meta = build_matched_training_dataframe(db, city_id=city_id, pollutant=pollutant)
        _update_job(db, job, status=JobStatus.RUNNING.value, progress=30)

        trained_models = train_and_evaluate_downscaling_suite(
            df=df,
            dataset_metadata=ds_meta,
            model_types=model_types,
            version_tag=params.get("dataset_version"),
        )
        _update_job(db, job, status=JobStatus.RUNNING.value, progress=70)

        created_model_ids: list[int] = []
        for item in trained_models:
            record = MLModel(
                model_name=item["model_name"],
                model_type=item["model_type"],
                version=item["version"],
                artifact_uri=item["artifact_uri"],
                dataset_version=item["dataset_version"],
                evaluation_metrics=item["evaluation_metrics"],
                feature_schema=item["feature_schema"],
                status="ready",
            )
            db.add(record)
            db.flush()
            created_model_ids.append(record.id)
        db.commit()

        forecast_model_id: int | None = None
        if include_forecasting and not df.empty:
            city_series = (
                df.groupby("observed_at", as_index=False)
                .agg(
                    concentration=("target_no2_ug_m3", "mean"),
                    temperature=("temperature_c", "mean"),
                    humidity=("humidity_pct", "mean"),
                    wind_speed=("wind_speed_ms", "mean"),
                    boundary_layer_height=("boundary_layer_height_m", "mean"),
                )
                .sort_values("observed_at")
            )
            try:
                fcst_item = train_forecast_models(
                    city_series_df=city_series,
                    city_name=ds_meta.get("city_name", f"city_{city_id}"),
                )
                fcst_model = MLModel(
                    model_name=fcst_item["model_name"],
                    model_type=fcst_item["model_type"],
                    version=fcst_item["version"],
                    artifact_uri=fcst_item["artifact_uri"],
                    dataset_version=fcst_item["dataset_version"],
                    evaluation_metrics=fcst_item["evaluation_metrics"],
                    feature_schema=fcst_item["feature_schema"],
                    status="ready",
                )
                db.add(fcst_model)
                db.flush()
                forecast_model_id = fcst_model.id
                db.commit()
            except InsufficientTrainingDataError:
                pass

        cache_service.invalidate_prefix("aq_summary")
        _update_job(
            db,
            job,
            status=JobStatus.COMPLETED.value,
            progress=100,
            parameters_patch={
                "created_model_ids": created_model_ids,
                "forecast_model_id": forecast_model_id,
                "samples_used": len(df),
            },
        )
    except Exception as exc:
        job = db.get(ProcessingJob, job_id)
        if job:
            _update_job(db, job, status=JobStatus.FAILED.value, progress=100, error_message=str(exc))
    finally:
        db.close()


def execute_downscaling_job(job_id: int) -> None:
    """Run fine-grid downscaling inference using a trained MLModel and persist Prediction + Hotspots."""
    db = SessionLocal()
    try:
        job = db.get(ProcessingJob, job_id)
        if not job:
            return
        params = job.parameters or {}
        city_id = int(params["city_id"])
        pollutant = str(params.get("pollutant", "NO2")).upper()
        grid_resolution = int(params.get("grid_resolution", 500))
        model_id = params.get("model_id")

        _update_job(db, job, status=JobStatus.RUNNING.value, progress=15)
        city = db.get(City, city_id)
        if not city:
            raise ValueError(f"City {city_id} not found.")

        if model_id is not None:
            model = db.get(MLModel, int(model_id))
        else:
            model = db.scalar(
                select(MLModel)
                .where(
                    MLModel.status == "ready",
                    MLModel.model_type.in_(["xgboost", "lightgbm", "random_forest", "satellite_only_linear"]),
                )
                .order_by(MLModel.training_date.desc())
                .limit(1)
            )
        if not model:
            raise ValueError(
                "No trained downscaling model is available. Trigger a training job (/api/v1/training/jobs) first."
            )

        # Gate experimental 100m resolution behind validation check
        if grid_resolution == 100:
            r2_val = float((model.evaluation_metrics or {}).get("r2", -1.0))
            if r2_val < 0.25:
                raise ValueError(
                    f"Experimental 100m grid rejected: model validation R^2 ({r2_val:.3f}) is below minimum threshold 0.25. Use 500m grid."
                )

        bounds = wkt_bounds(city.boundary_geometry)
        if not bounds:
            raise ValueError(f"City '{city.name}' lacks a valid boundary_geometry.")

        repo = GeoRepository(db)
        latest_sat = repo.get_latest_satellite_asset(city_id=city_id, pollutant=pollutant)
        weather_list = repo.list_weather_observations(city_id=city_id, limit=1)
        weather_ctx: dict[str, float] = {}
        if weather_list:
            w = weather_list[0]
            weather_ctx = {
                "temperature": float(w.temperature or 24.0),
                "humidity": float(w.humidity or 55.0),
                "wind_speed": float(w.wind_speed or 2.5),
                "wind_direction": float(w.wind_direction or 280.0),
                "precipitation": float(w.precipitation or 0.0),
                "boundary_layer_height": float(w.boundary_layer_height or 620.0),
            }
        if latest_sat and latest_sat.quality_metadata:
            weather_ctx["default_sat_no2_mol_m2"] = float(
                latest_sat.quality_metadata.get("mean_tropospheric_no2_mol_m2", 0.00014)
            )

        stations = list(db.scalars(select(Station).where(Station.city_id == city_id)).all())
        anchors: list[dict[str, float]] = []
        for st in stations:
            coords = wkt_point_coords(st.location_geometry)
            if not coords:
                continue
            cov = extract_station_static_covariates(st)
            anchors.append({"longitude": coords[0], "latitude": coords[1], **cov})

        target_dt = datetime.now(timezone.utc)
        if params.get("target_date"):
            try:
                target_dt = datetime.fromisoformat(str(params["target_date"]).replace("Z", "+00:00"))
                if target_dt.tzinfo is None:
                    target_dt = target_dt.replace(tzinfo=timezone.utc)
            except ValueError:
                pass

        _update_job(db, job, status=JobStatus.RUNNING.value, progress=50)
        out_dir = get_settings().storage_root / "predictions" / f"city_{city_id}"
        inf_result = run_fine_grid_inference(
            artifact_uri=model.artifact_uri,
            wgs84_bounds=bounds,
            satellite_raster_uri=latest_sat.raster_uri if latest_sat else None,
            weather_context=weather_ctx,
            target_time=target_dt,
            output_dir=out_dir,
            grid_resolution_m=grid_resolution,
            station_covariate_anchors=anchors,
        )

        _update_job(db, job, status=JobStatus.RUNNING.value, progress=80)
        prediction = Prediction(
            city_id=city_id,
            model_id=model.id,
            pollutant=pollutant,
            prediction_type="downscaling",
            valid_at=target_dt,
            grid_resolution=grid_resolution,
            raster_uri=inf_result["raster_uri"],
            uncertainty_raster_uri=inf_result["uncertainty_raster_uri"],
            prediction_metadata={
                **inf_result["metadata"],
                "satellite_asset_id": latest_sat.id if latest_sat else None,
                "model_type": model.model_type,
                "model_version": model.version,
            },
        )
        db.add(prediction)
        db.flush()

        # Detect spatial hotspots from this fine-grid prediction
        existing_hs = list(db.scalars(select(Hotspot).where(Hotspot.city_id == city_id)).all())
        hist_centroids = [c for h in existing_hs if (c := wkt_point_coords(h.geometry)) is not None]
        hs_result = detect_spatial_hotspots(
            lons=inf_result["lons"],
            lats=inf_result["lats"],
            values_ug_m3=inf_result["grid_2d"],
            threshold_ug_m3=float(params.get("hotspot_threshold_ug_m3", 55.0)),
            historical_hotspot_centroids=hist_centroids,
        )
        for hs in hs_result["hotspots"]:
            db.add(
                Hotspot(
                    city_id=city_id,
                    prediction_id=prediction.id,
                    geometry=hs["wkt"],
                    intensity=hs["intensity"],
                    persistence=hs["persistence"],
                )
            )
        prediction.prediction_metadata = {
            **(prediction.prediction_metadata or {}),
            "hotspot_count": len(hs_result["hotspots"]),
            "anomaly_count": len(hs_result["anomalies"]),
            "anomalies": hs_result["anomalies"],
        }
        db.commit()

        # Also refresh operational forecast prediction if a trained forecast model exists
        fcst_model = db.scalar(
            select(MLModel)
            .where(MLModel.status == "ready", MLModel.model_type == "forecast_lightgbm")
            .order_by(MLModel.training_date.desc())
            .limit(1)
        )
        if fcst_model and Path(fcst_model.artifact_uri).exists():
            obs_items, _ = repo.get_observations(city_id=city_id, pollutant=pollutant, limit=48)
            wf_rows = repo.list_weather_forecasts(city_id=city_id, limit=72)
            if obs_items:
                fcst_out = generate_multi_horizon_forecast(
                    artifact_uri=fcst_model.artifact_uri,
                    recent_series=obs_items,
                    weather_forecasts=[{"forecast_variables": w.forecast_variables} for w in wf_rows],
                )
                db.add(
                    Prediction(
                        city_id=city_id,
                        model_id=fcst_model.id,
                        pollutant=pollutant,
                        prediction_type="forecast",
                        valid_at=target_dt,
                        grid_resolution=grid_resolution,
                        prediction_metadata=fcst_out,
                    )
                )
                db.commit()

        cache_service.invalidate_prefix("aq_summary")
        _update_job(
            db,
            job,
            status=JobStatus.COMPLETED.value,
            progress=100,
            parameters_patch={"prediction_id": prediction.id, "hotspot_count": len(hs_result["hotspots"])},
        )
    except Exception as exc:
        job = db.get(ProcessingJob, job_id)
        if job:
            _update_job(db, job, status=JobStatus.FAILED.value, progress=100, error_message=str(exc))
    finally:
        db.close()


def execute_ingestion_job(job_id: int) -> None:
    """Execute external provider ingestion job with honest status reporting."""
    db = SessionLocal()
    try:
        job = db.get(ProcessingJob, job_id)
        if not job:
            return
        params = job.parameters or {}
        provider = str(params.get("provider", "sample"))
        city_id = int(params["city_id"])
        city = db.get(City, city_id)
        if not city:
            raise ValueError(f"City {city_id} not found.")

        _update_job(db, job, status=JobStatus.RUNNING.value, progress=25)
        bounds = wkt_bounds(city.boundary_geometry) or (76.84, 28.40, 77.52, 28.88)
        center = wkt_point_coords(city.center_geometry) or (77.2090, 28.6139)

        if provider == "sample":
            from app.services.sample_data import seed_demonstration_data

            summary = seed_demonstration_data(db, include_demo_users=True)
            _update_job(
                db,
                job,
                status=JobStatus.COMPLETED.value,
                progress=100,
                parameters_patch={"result": summary},
            )
            return

        if provider == "gee":
            from app.integrations.gee_adapter import GoogleEarthEngineAdapter

            res = GoogleEarthEngineAdapter().fetch_sentinel5p_no2_stats(
                bounds=bounds,
                start_date=params.get("start_date") or "2026-11-01",
                end_date=params.get("end_date") or "2026-11-15",
            )
        elif provider == "openaq":
            from app.integrations.openaq_adapter import OpenAQAdapter

            res = OpenAQAdapter().discover_locations(bbox=bounds, parameter=params.get("pollutant", "no2").lower())
        elif provider == "open_meteo":
            from app.integrations.open_meteo_adapter import OpenMeteoAdapter

            res = OpenMeteoAdapter().fetch_operational_forecast(latitude=center[1], longitude=center[0], forecast_days=3)
        elif provider == "cds":
            from app.integrations.cds_adapter import CopernicusCDSAdapter

            out_nc = get_settings().storage_root / "cds" / f"era5_city_{city_id}.nc"
            res = CopernicusCDSAdapter().download_era5_reanalysis(
                bbox=bounds, year="2026", month="11", days=["01"], output_path=out_nc
            )
        elif provider == "osm":
            from app.integrations.osm_adapter import OpenStreetMapAdapter

            res = OpenStreetMapAdapter().fetch_regional_geofeatures(bbox=bounds, allow_network=False)
        else:
            raise ValueError(f"Unsupported ingestion provider '{provider}'.")

        if res.status in {"not_configured", "temporarily_unavailable", "rate_limited"}:
            _update_job(
                db,
                job,
                status=JobStatus.FAILED.value,
                progress=100,
                error_message=f"[{res.status}] {res.error_message or 'Provider unavailable'}",
                parameters_patch={"provider_status": res.status},
            )
            return

        _update_job(
            db,
            job,
            status=JobStatus.COMPLETED.value,
            progress=100,
            parameters_patch={"provider_status": res.status, "record_count": len(res.records)},
        )
    except Exception as exc:
        job = db.get(ProcessingJob, job_id)
        if job:
            _update_job(db, job, status=JobStatus.FAILED.value, progress=100, error_message=str(exc))
    finally:
        db.close()
