"""Versioned 10-Day AQI & Pollutant Forecasting API endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.cache import cache_service
from app.core.database import SessionLocal, get_db
from app.ml.aqi import calculate_indian_aqi, canonical_pollutant, compute_pollutant_sub_index
from app.ml.downscaling import InsufficientTrainingDataError
from app.ml.forecast_10day import (
    NAMED_HORIZONS,
    SUPPORTED_POLLUTANTS,
    train_all_supported_pollutants_for_city,
)
from app.models import (
    City,
    ForecastModelMetric,
    ForecastRun,
    ForecastValue,
    JobStatus,
    MLModel,
    Observation,
    ProcessingJob,
    Station,
    User,
    UserRole,
)

router = APIRouter(prefix="/forecasts", tags=["10-Day AQI Forecasting"])


class ForecastTrainRequest(BaseModel):
    city_id: int
    pollutants: list[str] | None = Field(default=None, description="Subset of pollutants or null for all available")
    run_sync: bool = Field(default=False, description="Run synchronously when true; background job when false")


def _compute_current_city_aqi(db: Session, city_id: int) -> dict[str, Any]:
    """Compute current official CPCB Indian AQI from latest 24h persisted observations across all pollutants."""
    station_ids = list(db.scalars(select(Station.id).where(Station.city_id == city_id)).all())
    if not station_ids:
        return calculate_indian_aqi({}).to_dict()

    latest_by_pollutant: dict[str, float] = {}
    units_by_pollutant: dict[str, str] = {}
    latest_ts: datetime | None = None
    is_demo = False

    for p in SUPPORTED_POLLUTANTS:
        rows = list(
            db.scalars(
                select(Observation)
                .where(Observation.station_id.in_(station_ids), Observation.pollutant == p)
                .order_by(Observation.observed_at.desc())
                .limit(24)
            ).all()
        )
        if not rows:
            continue
        latest_by_pollutant[p] = round(sum(float(r.concentration) for r in rows) / len(rows), 2)
        units_by_pollutant[p] = rows[0].unit or ("mg/m3" if p == "CO" else "ug/m3")
        if rows[0].quality_flag == "synthetic_demo":
            is_demo = True
        ts = rows[0].observed_at
        if latest_ts is None or ts > latest_ts:
            latest_ts = ts

    res = calculate_indian_aqi(latest_by_pollutant, units=units_by_pollutant).to_dict()
    res["pollutant_averages"] = latest_by_pollutant
    res["latest_observed_at"] = latest_ts.isoformat() if latest_ts else None
    res["is_demonstration_data"] = is_demo
    return res


def _build_10day_payload(
    db: Session,
    *,
    city_id: int,
    pollutant: str,
    horizon: str = "10d",
) -> dict[str, Any]:
    p_code = canonical_pollutant(pollutant)
    city = db.get(City, city_id)
    if not city:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="City not found.")

    max_days = NAMED_HORIZONS.get(horizon.lower(), 10)
    current_aqi = _compute_current_city_aqi(db, city_id)

    latest_run = db.scalar(
        select(ForecastRun)
        .where(ForecastRun.city_id == city_id, ForecastRun.pollutant == p_code)
        .order_by(ForecastRun.issued_at.desc(), ForecastRun.id.desc())
        .limit(1)
    )
    if not latest_run:
        return {
            "status": "model_not_trained",
            "city_id": city.id,
            "city_name": city.name,
            "pollutant": p_code,
            "horizon": horizon,
            "max_days": max_days,
            "message": (
                f"No validated 10-day forecast model or forecast run exists yet for {city.name} ({p_code}). "
                "Trigger model training via POST /api/v1/forecasts/train or the 'Train 10-Day Forecast Models' button."
            ),
            "current_aqi": current_aqi,
            "aqi_supported": current_aqi["aqi_available"],
            "aqi_unavailable_reason": current_aqi["insufficiency_reason"],
            "daily_forecasts": [],
            "pollutant_contributions": [],
            "high_risk_periods": [],
            "summary": None,
            "validation_metrics": None,
        }

    cache_key = cache_service.build_key(
        "forecast_10d",
        city_id=city.id,
        pollutant=p_code,
        horizon=horizon,
        run_id=latest_run.id,
        model_version=latest_run.model_version,
        freshness=latest_run.input_data_freshness or "none",
    )
    cached = cache_service.get_json(cache_key)
    if cached:
        return cached

    values = list(
        db.scalars(
            select(ForecastValue)
            .where(ForecastValue.run_id == latest_run.id, ForecastValue.horizon_days <= max_days)
            .order_by(ForecastValue.horizon_days.asc())
        ).all()
    )

    # Gather latest forecast runs for peer pollutants to report pollutant contribution breakdown
    peer_latest: dict[str, dict[int, float]] = {}
    peer_units: dict[str, str] = {}
    for p in SUPPORTED_POLLUTANTS:
        prun = (
            latest_run
            if p == p_code
            else db.scalar(
                select(ForecastRun)
                .where(ForecastRun.city_id == city_id, ForecastRun.pollutant == p)
                .order_by(ForecastRun.issued_at.desc(), ForecastRun.id.desc())
                .limit(1)
            )
        )
        if not prun:
            continue
        pvals = db.scalars(
            select(ForecastValue).where(ForecastValue.run_id == prun.id, ForecastValue.horizon_days <= max_days)
        ).all()
        if pvals:
            peer_latest[p] = {v.horizon_days: float(v.predicted_concentration) for v in pvals}
            peer_units[p] = pvals[0].unit

    daily_out: list[dict[str, Any]] = []
    high_risk_periods: list[dict[str, Any]] = []
    for v in values:
        day_pollutants = {p: hmap[v.horizon_days] for p, hmap in peer_latest.items() if v.horizon_days in hmap}
        day_aqi = calculate_indian_aqi(day_pollutants, units=peer_units)
        effective_aqi = day_aqi.overall_aqi if day_aqi.aqi_available else v.aqi
        effective_cat = day_aqi.category if day_aqi.aqi_available else v.aqi_category
        sub_idx = v.pollutant_sub_index
        if sub_idx is None:
            sub_idx = compute_pollutant_sub_index(v.pollutant, v.predicted_concentration, v.unit)["sub_index"]

        uncertainty_halfwidth = round((v.upper_bound - v.lower_bound) / 2.0, 2)
        uncertainty_level = "low" if v.horizon_days <= 2 else ("moderate" if v.horizon_days <= 5 else "elevated")

        item = {
            "id": v.id,
            "valid_date": v.forecast_valid_date.date().isoformat(),
            "valid_at": v.forecast_valid_date.isoformat(),
            "horizon_days": v.horizon_days,
            "horizon_hours": v.horizon_hours,
            "pollutant": v.pollutant,
            "predicted_concentration": round(v.predicted_concentration, 2),
            "lower_bound": round(v.lower_bound, 2),
            "upper_bound": round(v.upper_bound, 2),
            "uncertainty_halfwidth": uncertainty_halfwidth,
            "uncertainty_level": uncertainty_level,
            "unit": v.unit,
            "aqi": effective_aqi,
            "aqi_category": effective_cat,
            "pollutant_sub_index": sub_idx,
            "dominant_pollutant": day_aqi.dominant_pollutant if day_aqi.aqi_available else None,
            "pollutant_breakdown": {
                p: {
                    "concentration": round(val, 2),
                    "unit": peer_units.get(p, "ug/m3"),
                    "sub_index": day_aqi.sub_indices[p]["sub_index"] if p in day_aqi.sub_indices else None,
                }
                for p, val in day_pollutants.items()
            },
            "weather": v.weather_context or {},
            "has_hourly_weather": bool(v.hourly_breakdown),
            "hourly_weather": (v.hourly_breakdown or [])[:24],
            "precaution": v.precaution_summary,
        }
        daily_out.append(item)

        if (effective_aqi is not None and effective_aqi >= 201) or (effective_aqi is None and sub_idx >= 150):
            high_risk_periods.append(
                {
                    "valid_date": item["valid_date"],
                    "horizon_days": v.horizon_days,
                    "aqi": effective_aqi,
                    "aqi_category": effective_cat or "Elevated Sub-Index",
                    "predicted_concentration": item["predicted_concentration"],
                    "pollutant": v.pollutant,
                    "uncertainty_level": uncertainty_level,
                    "reason": (
                        f"Predicted AQI {effective_aqi} ({effective_cat})"
                        if effective_aqi is not None
                        else f"Predicted {v.pollutant} {item['predicted_concentration']} {v.unit} (sub-index {sub_idx})"
                    ),
                }
            )

    # Trend, highest & lowest pollution days
    highest_day = max(daily_out, key=lambda d: d["aqi"] if d["aqi"] is not None else d["predicted_concentration"]) if daily_out else None
    lowest_day = min(daily_out, key=lambda d: d["aqi"] if d["aqi"] is not None else d["predicted_concentration"]) if daily_out else None

    trend_direction = "stable"
    trend_delta_pct = 0.0
    if len(daily_out) >= 2:
        first_half = sum(d["predicted_concentration"] for d in daily_out[: max(1, len(daily_out) // 2)]) / max(1, len(daily_out) // 2)
        second_half = sum(d["predicted_concentration"] for d in daily_out[len(daily_out) // 2 :]) / max(1, len(daily_out) - len(daily_out) // 2)
        if first_half > 0:
            trend_delta_pct = round(((second_half - first_half) / first_half) * 100.0, 1)
        if trend_delta_pct >= 5.0:
            trend_direction = "increasing"
        elif trend_delta_pct <= -5.0:
            trend_direction = "decreasing"

    # Pollutant contributions (mean predicted sub-index over forecast window)
    pollutant_contributions: list[dict[str, Any]] = []
    for p, hmap in sorted(peer_latest.items()):
        mean_conc = round(sum(hmap.values()) / len(hmap), 2)
        sub = compute_pollutant_sub_index(p, mean_conc, peer_units.get(p, "ug/m3"))
        pollutant_contributions.append(
            {
                "pollutant": p,
                "mean_predicted_concentration": mean_conc,
                "unit": peer_units.get(p, "ug/m3"),
                "mean_sub_index": sub["sub_index"],
                "category": sub["sub_index_category"],
            }
        )

    # Fetch validation metrics for this run/model version
    metric_rows = list(
        db.scalars(
            select(ForecastModelMetric)
            .where(
                ForecastModelMetric.city_id == city_id,
                ForecastModelMetric.pollutant == p_code,
                ForecastModelMetric.model_version == latest_run.model_version,
            )
            .order_by(ForecastModelMetric.horizon_days.asc(), ForecastModelMetric.model_type.asc())
        ).all()
    )
    selected_metrics = [m for m in metric_rows if m.is_selected]
    mean_r2 = round(sum(m.r2 for m in selected_metrics) / len(selected_metrics), 3) if selected_metrics else None
    mean_mae = round(sum(m.mae for m in selected_metrics) / len(selected_metrics), 2) if selected_metrics else None
    mean_rmse = round(sum(m.rmse for m in selected_metrics) / len(selected_metrics), 2) if selected_metrics else None
    mean_cov = (
        round(sum((m.interval_coverage or 0.0) for m in selected_metrics) / len(selected_metrics), 3)
        if selected_metrics
        else None
    )

    confidence_label = "Unavailable"
    if mean_r2 is not None and mean_cov is not None:
        if mean_r2 >= 0.65 and mean_cov >= 0.7:
            confidence_label = "Moderate-High (short horizons) / Decreasing at Days 6-10"
        elif mean_r2 >= 0.35:
            confidence_label = "Moderate (validates above climatology; wider bands Days 5-10)"
        else:
            confidence_label = "Limited Skill — interpret with prediction intervals"

    aqi_supported = any(d["aqi"] is not None for d in daily_out)
    aqi_reason = (
        None
        if aqi_supported
        else (
            latest_run.aqi_unavailable_reason
            or "Overall Indian AQI requires >=3 trained pollutants including PM2.5 or PM10; individual pollutant sub-index is shown."
        )
    )

    payload = {
        "status": "available",
        "run_id": latest_run.id,
        "city_id": city.id,
        "city_name": city.name,
        "state": city.state,
        "pollutant": p_code,
        "horizon": horizon,
        "max_days": max_days,
        "issued_at": latest_run.issued_at.isoformat(),
        "model_version": latest_run.model_version,
        "model_type": latest_run.model_type,
        "data_source": latest_run.data_source,
        "input_data_freshness": latest_run.input_data_freshness,
        "validation_status": latest_run.validation_status,
        "is_demonstration_data": bool((latest_run.run_metadata or {}).get("is_demonstration_data", False)),
        "aqi_supported": aqi_supported,
        "aqi_unavailable_reason": aqi_reason,
        "current_aqi": current_aqi,
        "summary": {
            "highest_pollution_day": highest_day,
            "lowest_pollution_day": lowest_day,
            "trend_direction": trend_direction,
            "trend_delta_pct": trend_delta_pct,
            "high_risk_day_count": len(high_risk_periods),
            "confidence_label": confidence_label,
        },
        "high_risk_periods": high_risk_periods,
        "daily_forecasts": daily_out,
        "pollutant_contributions": pollutant_contributions,
        "validation_metrics": {
            "mean_mae": mean_mae,
            "mean_rmse": mean_rmse,
            "mean_r2": mean_r2,
            "mean_interval_coverage_80pct": mean_cov,
            "methodology": "Direct Multi-Horizon Forecasting (Days 1-10) with Chronological Rolling-Origin Backtesting & Conformal 80% Intervals",
            "uncertainty_notice": (
                "Forecast uncertainty increases with lead time (Days 1-3 highest skill; Days 6-10 reflect synoptic NWP weather uncertainty). "
                "All values are model forecasts conditioned on forecast-available weather covariates, not measured readings."
            ),
        },
    }
    cache_service.set_json(cache_key, payload, ttl_seconds=300)
    return payload


@router.get("/10-day")
def get_10day_forecast(
    city_id: int = Query(...),
    pollutant: str = Query(default="NO2"),
    horizon: str = Query(default="10d", pattern="^(24h|48h|3d|5d|7d|10d)$"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _build_10day_payload(db, city_id=city_id, pollutant=pollutant, horizon=horizon)


@router.get("/daily")
def get_daily_forecasts(
    city_id: int = Query(...),
    pollutant: str = Query(default="NO2"),
    horizon_days: int = Query(default=10, ge=1, le=10),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    horizon_key = next((k for k, v in NAMED_HORIZONS.items() if v >= horizon_days), "10d")
    full = _build_10day_payload(db, city_id=city_id, pollutant=pollutant, horizon=horizon_key)
    full["daily_forecasts"] = [d for d in full.get("daily_forecasts", []) if d["horizon_days"] <= horizon_days]
    return full


@router.get("/models")
def list_forecast_models(
    city_id: int | None = Query(default=None),
    pollutant: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(MLModel).where(MLModel.model_type.like("forecast%")).order_by(MLModel.training_date.desc()).limit(50)
    rows = list(db.scalars(stmt).all())
    city_name = db.get(City, city_id).name if city_id and db.get(City, city_id) else None
    items: list[dict[str, Any]] = []
    for m in rows:
        if city_name and city_name.lower() not in m.model_name.lower():
            continue
        if pollutant and canonical_pollutant(pollutant).lower().replace(".", "") not in m.model_type.lower():
            continue
        items.append(
            {
                "id": m.id,
                "model_name": m.model_name,
                "model_type": m.model_type,
                "version": m.version,
                "dataset_version": m.dataset_version,
                "training_date": m.training_date.isoformat(),
                "status": m.status,
                "evaluation_metrics": m.evaluation_metrics,
                "feature_schema": m.feature_schema,
            }
        )
    return {"items": items, "total": len(items)}


@router.get("/metrics")
def get_forecast_metrics(
    city_id: int = Query(...),
    pollutant: str = Query(default="NO2"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    p_code = canonical_pollutant(pollutant)
    latest_version = db.scalar(
        select(ForecastModelMetric.model_version)
        .where(ForecastModelMetric.city_id == city_id, ForecastModelMetric.pollutant == p_code)
        .order_by(ForecastModelMetric.evaluated_at.desc())
        .limit(1)
    )
    if not latest_version:
        return {
            "status": "no_metrics",
            "city_id": city_id,
            "pollutant": p_code,
            "model_version": None,
            "by_model": [],
            "by_horizon": [],
        }

    rows = list(
        db.scalars(
            select(ForecastModelMetric)
            .where(
                ForecastModelMetric.city_id == city_id,
                ForecastModelMetric.pollutant == p_code,
                ForecastModelMetric.model_version == latest_version,
            )
            .order_by(ForecastModelMetric.horizon_days.asc(), ForecastModelMetric.model_type.asc())
        ).all()
    )

    by_model_map: dict[str, list[ForecastModelMetric]] = {}
    for r in rows:
        by_model_map.setdefault(r.model_type, []).append(r)

    by_model = []
    for mtype, mrows in sorted(by_model_map.items()):
        by_model.append(
            {
                "model_type": mtype,
                "model_name": mrows[0].model_name,
                "horizons_evaluated": len(mrows),
                "mean_mae": round(sum(r.mae for r in mrows) / len(mrows), 3),
                "mean_rmse": round(sum(r.rmse for r in mrows) / len(mrows), 3),
                "mean_r2": round(sum(r.r2 for r in mrows) / len(mrows), 3),
                "mean_mbe": round(sum(r.mbe for r in mrows) / len(mrows), 3),
                "mean_interval_coverage": round(sum((r.interval_coverage or 0.0) for r in mrows) / len(mrows), 3),
                "selected_horizons_count": sum(1 for r in mrows if r.is_selected),
            }
        )

    by_horizon = [
        {
            "horizon_days": r.horizon_days,
            "model_type": r.model_type,
            "mae": round(r.mae, 3),
            "rmse": round(r.rmse, 3),
            "r2": round(r.r2, 3),
            "mbe": round(r.mbe, 3),
            "interval_coverage": round(r.interval_coverage or 0.0, 3),
            "backtest_folds": r.backtest_folds,
            "is_selected": r.is_selected,
        }
        for r in rows
    ]

    return {
        "status": "available",
        "city_id": city_id,
        "pollutant": p_code,
        "model_version": latest_version,
        "by_model": by_model,
        "by_horizon": by_horizon,
    }


def _execute_10day_training_bg(job_id: int, city_id: int, pollutants: list[str] | None) -> None:
    db = SessionLocal()
    try:
        job = db.get(ProcessingJob, job_id)
        if not job:
            return
        job.status = JobStatus.RUNNING.value
        job.progress = 15
        db.commit()

        result = train_all_supported_pollutants_for_city(db, city_id=city_id, pollutants=pollutants)
        cache_service.invalidate_prefix("forecast_10d")

        job = db.get(ProcessingJob, job_id)
        if job:
            job.status = JobStatus.COMPLETED.value if result["trained_pollutants"] else JobStatus.FAILED.value
            job.progress = 100
            job.parameters = {**(job.parameters or {}), "result": result}
            if not result["trained_pollutants"]:
                job.error_message = "Insufficient historical data for all requested pollutants."
            job.completed_at = datetime.now(timezone.utc)
            db.commit()
    except Exception as exc:
        job = db.get(ProcessingJob, job_id)
        if job:
            job.status = JobStatus.FAILED.value
            job.progress = 100
            job.error_message = str(exc)
            job.completed_at = datetime.now(timezone.utc)
            db.commit()
    finally:
        db.close()


@router.post("/train", status_code=status.HTTP_202_ACCEPTED)
def train_10day_forecasts(
    payload: ForecastTrainRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.RESEARCHER, UserRole.ANALYST, UserRole.ADMIN)),
) -> dict[str, Any]:
    city = db.get(City, payload.city_id)
    if not city:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="City not found.")

    job = ProcessingJob(
        job_type="forecast_10day_training",
        status=JobStatus.PENDING.value,
        progress=0,
        parameters={"city_id": payload.city_id, "pollutants": payload.pollutants},
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    if payload.run_sync:
        try:
            result = train_all_supported_pollutants_for_city(
                db, city_id=payload.city_id, pollutants=payload.pollutants
            )
            cache_service.invalidate_prefix("forecast_10d")
            job.status = JobStatus.COMPLETED.value if result["trained_pollutants"] else JobStatus.FAILED.value
            job.progress = 100
            job.parameters = {**(job.parameters or {}), "result": result}
            if not result["trained_pollutants"]:
                job.error_message = "No pollutants had sufficient historical data (>=18 days) for 10-day training."
            job.completed_at = datetime.now(timezone.utc)
            db.commit()
            return {
                "job_id": job.id,
                "status": job.status,
                "city_id": city.id,
                "city_name": city.name,
                **result,
            }
        except InsufficientTrainingDataError as exc:
            job.status = JobStatus.FAILED.value
            job.error_message = str(exc)
            job.completed_at = datetime.now(timezone.utc)
            db.commit()
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    background_tasks.add_task(_execute_10day_training_bg, job.id, payload.city_id, payload.pollutants)
    return {
        "job_id": job.id,
        "status": job.status,
        "city_id": city.id,
        "city_name": city.name,
        "message": "10-day multi-horizon forecast training queued.",
    }
