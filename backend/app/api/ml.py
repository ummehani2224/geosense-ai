from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response, status
from fastapi.responses import FileResponse
from shapely import wkt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.storage import safe_resolve_path
from app.geospatial.grid import polygon_area_km2
from app.geospatial.rasters import render_xyz_tile, sample_raster_lonlat
from app.models import (
    City,
    Hotspot,
    JobStatus,
    MLModel,
    Prediction,
    ProcessingJob,
    SatelliteAsset,
    User,
)
from app.schemas.ml_ops import (
    DownscalingJobRequest,
    HotspotResponse,
    MLModelResponse,
    PredictionResponse,
    ProcessingJobResponse,
)
from app.services.jobs import execute_downscaling_job
from app.utils.geo import wkt_point_coords, wkt_to_geojson

router = APIRouter(tags=["Machine Learning & Spatial Intelligence"])


def _serialize_prediction(p: Prediction, model: MLModel | None) -> PredictionResponse:
    settings = get_settings()
    tile_url = (
        f"{settings.API_PREFIX}/predictions/{p.id}/tiles/{{z}}/{{x}}/{{y}}"
        if p.raster_uri
        else None
    )
    return PredictionResponse(
        id=p.id,
        city_id=p.city_id,
        model_id=p.model_id,
        model_name=model.model_name if model else None,
        model_version=model.version if model else None,
        pollutant=p.pollutant,
        prediction_type=p.prediction_type,
        issued_at=p.issued_at,
        valid_at=p.valid_at,
        grid_resolution=p.grid_resolution,
        raster_uri=p.raster_uri,
        uncertainty_raster_uri=p.uncertainty_raster_uri,
        metadata=p.prediction_metadata,
        tile_url_template=tile_url,
    )


@router.post("/downscaling/jobs", response_model=ProcessingJobResponse, status_code=status.HTTP_202_ACCEPTED)
def start_downscaling_job(
    payload: DownscalingJobRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> ProcessingJobResponse:
    if not db.get(City, payload.city_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="City not found.")
    job = ProcessingJob(
        job_type="downscaling",
        status=JobStatus.PENDING.value,
        progress=0,
        parameters=payload.model_dump(),
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    background_tasks.add_task(execute_downscaling_job, job.id)
    return ProcessingJobResponse.model_validate(job)


@router.get("/predictions", response_model=list[PredictionResponse])
def list_predictions(
    city_id: int | None = Query(default=None),
    pollutant: str | None = Query(default=None),
    prediction_type: str | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[PredictionResponse]:
    stmt = select(Prediction).order_by(Prediction.issued_at.desc()).limit(limit)
    if city_id is not None:
        stmt = stmt.where(Prediction.city_id == city_id)
    if pollutant:
        stmt = stmt.where(Prediction.pollutant == pollutant.upper())
    if prediction_type:
        stmt = stmt.where(Prediction.prediction_type == prediction_type)
    rows = db.scalars(stmt).all()
    models = {m.id: m for m in db.scalars(select(MLModel)).all()}
    return [_serialize_prediction(p, models.get(p.model_id)) for p in rows]


@router.get("/predictions/{prediction_id}", response_model=PredictionResponse)
def get_prediction(prediction_id: int, db: Session = Depends(get_db)) -> PredictionResponse:
    pred = db.get(Prediction, prediction_id)
    if not pred:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prediction not found.")
    model = db.get(MLModel, pred.model_id) if pred.model_id else None
    return _serialize_prediction(pred, model)


@router.get("/predictions/{prediction_id}/sample")
def sample_prediction_point(
    prediction_id: int,
    lon: float = Query(..., ge=-180, le=180),
    lat: float = Query(..., ge=-90, le=90),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    pred = db.get(Prediction, prediction_id)
    if not pred:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prediction not found.")
    if not pred.raster_uri or not Path(pred.raster_uri).exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prediction raster unavailable.")

    est_val = sample_raster_lonlat(Path(pred.raster_uri), lon, lat)
    unc_val = (
        sample_raster_lonlat(Path(pred.uncertainty_raster_uri), lon, lat)
        if pred.uncertainty_raster_uri and Path(pred.uncertainty_raster_uri).exists()
        else None
    )
    if est_val is None:
        return {
            "prediction_id": pred.id,
            "longitude": lon,
            "latitude": lat,
            "status": "outside_grid_bounds",
            "estimated_no2_ug_m3": None,
            "uncertainty_halfwidth_ug_m3": None,
        }
    return {
        "prediction_id": pred.id,
        "longitude": lon,
        "latitude": lat,
        "status": "estimated",
        "pollutant": pred.pollutant,
        "estimated_no2_ug_m3": est_val,
        "uncertainty_halfwidth_ug_m3": unc_val,
        "unit": "ug/m3",
        "grid_resolution_m": pred.grid_resolution,
        "provenance_notice": "AI-estimated ground-level concentration; not a direct monitoring sensor reading.",
    }


@router.get("/predictions/{prediction_id}/tiles/{z}/{x}/{y}")
def get_prediction_tile(
    prediction_id: int,
    z: int,
    x: int,
    y: int,
    layer: str = Query(default="prediction", pattern="^(prediction|uncertainty)$"),
    db: Session = Depends(get_db),
) -> Response:
    pred = db.get(Prediction, prediction_id)
    if not pred:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prediction not found.")
    uri = pred.uncertainty_raster_uri if layer == "uncertainty" else pred.raster_uri
    if not uri:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requested raster layer unavailable.")

    raster_path = Path(uri)
    png_bytes = render_xyz_tile(
        raster_path,
        z=z,
        x=x,
        y=y,
        palette="uncertainty" if layer == "uncertainty" else "no2",
        vmin=0.0,
        vmax=30.0 if layer == "uncertainty" else 110.0,
    )
    return Response(content=png_bytes, media_type="image/png", headers={"Cache-Control": "public, max-age=300"})


@router.get("/predictions/{prediction_id}/download")
def download_prediction_geotiff(
    prediction_id: int,
    layer: str = Query(default="prediction", pattern="^(prediction|uncertainty)$"),
    db: Session = Depends(get_db),
) -> FileResponse:
    pred = db.get(Prediction, prediction_id)
    if not pred:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prediction not found.")
    uri = pred.uncertainty_raster_uri if layer == "uncertainty" else pred.raster_uri
    if not uri:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Raster file unavailable.")
    resolved = safe_resolve_path(get_settings().storage_root, str(Path(uri).resolve().relative_to(get_settings().storage_root)))
    if not resolved.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Raster file not found on storage.")
    return FileResponse(path=str(resolved), filename=resolved.name, media_type="image/tiff")


@router.get("/satellite/assets/{asset_id}/tiles/{z}/{x}/{y}")
def get_satellite_asset_tile(
    asset_id: int,
    z: int,
    x: int,
    y: int,
    db: Session = Depends(get_db),
) -> Response:
    asset = db.get(SatelliteAsset, asset_id)
    if not asset or not asset.raster_uri:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Satellite asset not found.")
    png_bytes = render_xyz_tile(
        Path(asset.raster_uri),
        z=z,
        x=x,
        y=y,
        palette="satellite",
        vmin=0.00004,
        vmax=0.00024,
    )
    return Response(content=png_bytes, media_type="image/png", headers={"Cache-Control": "public, max-age=300"})


@router.get("/forecasts")
def get_forecasts(
    city_id: int = Query(...),
    pollutant: str = Query(default="NO2"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    fcst_model = db.scalar(
        select(MLModel)
        .where(MLModel.status == "ready", MLModel.model_type == "forecast_lightgbm")
        .order_by(MLModel.training_date.desc())
        .limit(1)
    )
    latest_fcst = db.scalar(
        select(Prediction)
        .where(
            Prediction.city_id == city_id,
            Prediction.pollutant == pollutant.upper(),
            Prediction.prediction_type == "forecast",
        )
        .order_by(Prediction.issued_at.desc())
        .limit(1)
    )
    if not fcst_model or not latest_fcst:
        return {
            "city_id": city_id,
            "pollutant": pollutant.upper(),
            "status": "model_not_trained",
            "message": "No trained forecast model or forecast output is available for this city yet. Run a training job to generate verified 24h/48h/72h forecasts.",
            "horizons": {},
            "points": [],
            "evaluation_metrics": None,
        }
    meta = latest_fcst.prediction_metadata or {}
    return {
        "city_id": city_id,
        "pollutant": pollutant.upper(),
        "status": "available",
        "prediction_id": latest_fcst.id,
        "issued_at": meta.get("issued_at", latest_fcst.issued_at.isoformat()),
        "model_id": fcst_model.id,
        "model_name": fcst_model.model_name,
        "model_version": fcst_model.version,
        "unit": "ug/m3",
        "horizons": meta.get("horizons", {}),
        "points": meta.get("points", []),
        "evaluation_metrics": fcst_model.evaluation_metrics,
    }


@router.get("/hotspots", response_model=list[HotspotResponse])
def list_hotspots(
    city_id: int | None = Query(default=None),
    prediction_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[HotspotResponse]:
    stmt = select(Hotspot).order_by(Hotspot.intensity.desc(), Hotspot.persistence.desc()).limit(50)
    if city_id is not None:
        stmt = stmt.where(Hotspot.city_id == city_id)
    if prediction_id is not None:
        stmt = stmt.where(Hotspot.prediction_id == prediction_id)
    rows = db.scalars(stmt).all()

    results: list[HotspotResponse] = []
    for h in rows:
        geom = wkt_to_geojson(h.geometry)
        centroid = wkt_point_coords(h.geometry)
        area = None
        try:
            cleaned = h.geometry.split(";", 1)[-1] if h.geometry.startswith("SRID=") else h.geometry
            poly = wkt.loads(cleaned)
            area = polygon_area_km2(poly)
        except Exception:
            area = None
        severity = "critical" if h.intensity >= 80 else ("high" if h.intensity >= 65 else "elevated")
        if geom:
            results.append(
                HotspotResponse(
                    id=h.id,
                    city_id=h.city_id,
                    prediction_id=h.prediction_id,
                    geometry=geom,
                    intensity=round(h.intensity, 2),
                    persistence=round(h.persistence, 2),
                    detected_at=h.detected_at,
                    centroid=[round(centroid[0], 5), round(centroid[1], 5)] if centroid else None,
                    area_km2=area,
                    severity=severity,
                )
            )
    return results


@router.get("/models", response_model=list[MLModelResponse])
def list_models(db: Session = Depends(get_db)) -> list[MLModelResponse]:
    rows = db.scalars(select(MLModel).order_by(MLModel.training_date.desc(), MLModel.id.desc())).all()
    return [MLModelResponse.model_validate(m) for m in rows]


@router.get("/models/{model_id}/metrics")
def get_model_metrics(model_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    model = db.get(MLModel, model_id)
    if not model:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ML model not found.")
    return {
        "id": model.id,
        "model_name": model.model_name,
        "model_type": model.model_type,
        "version": model.version,
        "dataset_version": model.dataset_version,
        "training_date": model.training_date.isoformat(),
        "status": model.status,
        "evaluation_metrics": model.evaluation_metrics or {},
        "feature_schema": model.feature_schema or {},
    }


@router.get("/models/{model_id}/explanations")
def get_model_explanations(model_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    model = db.get(MLModel, model_id)
    if not model:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ML model not found.")
    metrics = model.evaluation_metrics or {}
    shap_items = metrics.get("shap_importance", [])
    return {
        "model_id": model.id,
        "model_name": model.model_name,
        "version": model.version,
        "status": "available" if shap_items else "unavailable_for_model_type",
        "global_feature_importance": shap_items,
        "uncertainty": metrics.get("uncertainty"),
        "scientific_notice": (
            "SHAP values quantify feature contributions to model predictions and do not establish physical or emission causality."
        ),
    }
