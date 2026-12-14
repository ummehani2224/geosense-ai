from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.storage import safe_resolve_path
from app.models import (
    Alert,
    AlertEvent,
    City,
    EnvironmentalAlert,
    ForecastRun,
    ForecastValue,
    NotificationPreference,
    Observation,
    Report,
    Station,
    User,
    UserRole,
)
from app.repositories.geo_repo import GeoRepository
from app.schemas.ml_ops import (
    AlertCreateRequest,
    AlertEventResponse,
    AlertResponse,
    AlertUpdateRequest,
    ReportCreateRequest,
    ReportResponse,
)
from app.services.reports import generate_environmental_report

router = APIRouter(tags=["Reports & Alerts"])


@router.get("/alerts", response_model=list[AlertResponse])
def list_alerts(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[AlertResponse]:
    stmt = select(Alert, City.name).join(City, City.id == Alert.city_id).order_by(Alert.created_at.desc())
    if current_user.role != UserRole.ADMIN.value:
        stmt = stmt.where(Alert.user_id == current_user.id)
    rows = db.execute(stmt).all()
    return [
        AlertResponse(
            id=a.id,
            user_id=a.user_id,
            city_id=a.city_id,
            city_name=c_name,
            pollutant=a.pollutant,
            threshold=a.threshold,
            enabled=a.enabled,
            created_at=a.created_at,
        )
        for a, c_name in rows
    ]


@router.post("/alerts", response_model=AlertResponse, status_code=status.HTTP_201_CREATED)
def create_alert(
    payload: AlertCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AlertResponse:
    city = db.get(City, payload.city_id)
    if not city:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="City not found.")
    alert = Alert(
        user_id=current_user.id,
        city_id=payload.city_id,
        pollutant=payload.pollutant.upper(),
        threshold=payload.threshold,
        enabled=payload.enabled,
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return AlertResponse(
        id=alert.id,
        user_id=alert.user_id,
        city_id=alert.city_id,
        city_name=city.name,
        pollutant=alert.pollutant,
        threshold=alert.threshold,
        enabled=alert.enabled,
        created_at=alert.created_at,
    )


@router.patch("/alerts/{alert_id}", response_model=AlertResponse)
def update_alert(
    alert_id: int,
    payload: AlertUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AlertResponse:
    alert = db.get(Alert, alert_id)
    if not alert:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found.")
    if alert.user_id != current_user.id and current_user.role != UserRole.ADMIN.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot modify another user's alert.")
    if payload.threshold is not None:
        alert.threshold = payload.threshold
    if payload.enabled is not None:
        alert.enabled = payload.enabled
    db.commit()
    db.refresh(alert)
    city = db.get(City, alert.city_id)
    return AlertResponse(
        id=alert.id,
        user_id=alert.user_id,
        city_id=alert.city_id,
        city_name=city.name if city else None,
        pollutant=alert.pollutant,
        threshold=alert.threshold,
        enabled=alert.enabled,
        created_at=alert.created_at,
    )


@router.delete("/alerts/{alert_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_alert(
    alert_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    alert = db.get(Alert, alert_id)
    if not alert:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found.")
    if alert.user_id != current_user.id and current_user.role != UserRole.ADMIN.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot delete another user's alert.")
    db.delete(alert)
    db.commit()


@router.get("/alerts/history", response_model=list[AlertEventResponse])
def list_alert_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[AlertEventResponse]:
    stmt = (
        select(AlertEvent, Alert, City.name)
        .join(Alert, Alert.id == AlertEvent.alert_id)
        .join(City, City.id == Alert.city_id)
        .order_by(AlertEvent.triggered_at.desc())
        .limit(100)
    )
    if current_user.role != UserRole.ADMIN.value:
        stmt = stmt.where(Alert.user_id == current_user.id)
    rows = db.execute(stmt).all()
    return [
        AlertEventResponse(
            id=ev.id,
            alert_id=ev.alert_id,
            city_name=c_name,
            pollutant=al.pollutant,
            threshold=al.threshold,
            observed_value=ev.observed_value,
            triggered_at=ev.triggered_at,
            delivery_status=ev.delivery_status,
        )
        for ev, al, c_name in rows
    ]


@router.post("/alerts/evaluate")
def evaluate_alerts(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Evaluate enabled alerts against the latest persisted observations."""
    stmt = select(Alert).where(Alert.enabled.is_(True))
    if current_user.role != UserRole.ADMIN.value:
        stmt = stmt.where(Alert.user_id == current_user.id)
    alerts = db.scalars(stmt).all()
    repo = GeoRepository(db)
    triggered = 0
    for al in alerts:
        obs, _ = repo.get_observations(city_id=al.city_id, pollutant=al.pollutant, limit=24)
        if not obs:
            continue
        peak = max(o["concentration"] for o in obs)
        if peak >= al.threshold:
            db.add(AlertEvent(alert_id=al.id, observed_value=peak, delivery_status="in_app_delivered"))
            triggered += 1
    db.commit()
    return {"evaluated": len(alerts), "triggered": triggered}


@router.get("/reports", response_model=list[ReportResponse])
def list_reports(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[ReportResponse]:
    settings = get_settings()
    stmt = select(Report, City.name).join(City, City.id == Report.city_id).order_by(Report.generated_at.desc()).limit(50)
    if current_user.role != UserRole.ADMIN.value:
        stmt = stmt.where(Report.user_id == current_user.id)
    rows = db.execute(stmt).all()
    return [
        ReportResponse(
            id=r.id,
            user_id=r.user_id,
            city_id=r.city_id,
            city_name=c_name,
            report_type=r.report_type,
            file_uri=r.file_uri,
            generated_at=r.generated_at,
            download_url=f"{settings.API_PREFIX}/reports/{r.id}/download",
        )
        for r, c_name in rows
    ]


@router.post("/reports", response_model=ReportResponse, status_code=status.HTTP_201_CREATED)
def create_report(
    payload: ReportCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ReportResponse:
    city = db.get(City, payload.city_id)
    if not city:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="City not found.")
    try:
        report = generate_environmental_report(
            db,
            city_id=payload.city_id,
            report_type=payload.report_type,
            user_id=current_user.id,
            pollutant=payload.pollutant,
            start_date=payload.start_date,
            end_date=payload.end_date,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    settings = get_settings()
    return ReportResponse(
        id=report.id,
        user_id=report.user_id,
        city_id=report.city_id,
        city_name=city.name,
        report_type=report.report_type,
        file_uri=report.file_uri,
        generated_at=report.generated_at,
        download_url=f"{settings.API_PREFIX}/reports/{report.id}/download",
    )


@router.get("/reports/{report_id}", response_model=ReportResponse)
def get_report(
    report_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ReportResponse:
    report = db.get(Report, report_id)
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")
    if report.user_id != current_user.id and current_user.role != UserRole.ADMIN.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    city = db.get(City, report.city_id)
    settings = get_settings()
    return ReportResponse(
        id=report.id,
        user_id=report.user_id,
        city_id=report.city_id,
        city_name=city.name if city else None,
        report_type=report.report_type,
        file_uri=report.file_uri,
        generated_at=report.generated_at,
        download_url=f"{settings.API_PREFIX}/reports/{report.id}/download",
    )


@router.get("/reports/{report_id}/download")
def download_report(
    report_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FileResponse:
    report = db.get(Report, report_id)
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")
    if report.user_id != current_user.id and current_user.role != UserRole.ADMIN.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    storage_root = get_settings().storage_root
    target = Path(report.file_uri).resolve()
    try:
        rel = str(target.relative_to(storage_root))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid report file path.") from exc
    resolved = safe_resolve_path(storage_root, rel)
    if not resolved.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report file missing from storage.")

    media_map = {
        ".pdf": "application/pdf",
        ".csv": "text/csv",
        ".geojson": "application/geo+json",
        ".tif": "image/tiff",
    }
    return FileResponse(
        path=str(resolved),
        filename=resolved.name,
        media_type=media_map.get(resolved.suffix.lower(), "application/octet-stream"),
    )


# ---------------------------------------------------------------------------
# Extended Forecast, AQI, Freshness & Personalized Precaution Alerts
# ---------------------------------------------------------------------------


class NotificationPreferenceUpdate(BaseModel):
    forecast_alerts_enabled: bool = True
    aqi_threshold: int = Field(default=200, ge=50, le=500)
    pollutant_thresholds: dict[str, float] = Field(default_factory=lambda: {"NO2": 80.0, "PM2.5": 90.0, "PM10": 150.0})
    high_pollution_day_enabled: bool = True
    forecast_shift_enabled: bool = True
    freshness_alert_enabled: bool = True
    personal_precaution_enabled: bool = False
    email_enabled: bool = False
    cooldown_hours: int = Field(default=6, ge=1, le=72)


def _get_or_create_notif_pref(db: Session, user_id: int) -> NotificationPreference:
    pref = db.scalar(select(NotificationPreference).where(NotificationPreference.user_id == user_id))
    if not pref:
        pref = NotificationPreference(
            user_id=user_id,
            pollutant_thresholds={"NO2": 80.0, "PM2.5": 90.0, "PM10": 150.0},
        )
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return pref


@router.get("/alerts/preferences")
def get_notification_preferences(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    pref = _get_or_create_notif_pref(db, current_user.id)
    settings = get_settings()
    return {
        "forecast_alerts_enabled": pref.forecast_alerts_enabled,
        "aqi_threshold": pref.aqi_threshold,
        "pollutant_thresholds": pref.pollutant_thresholds or {},
        "high_pollution_day_enabled": pref.high_pollution_day_enabled,
        "forecast_shift_enabled": pref.forecast_shift_enabled,
        "freshness_alert_enabled": pref.freshness_alert_enabled,
        "personal_precaution_enabled": pref.personal_precaution_enabled,
        "email_enabled": pref.email_enabled and settings.EMAIL_ENABLED,
        "email_provider_configured": settings.EMAIL_ENABLED,
        "cooldown_hours": pref.cooldown_hours,
    }


@router.put("/alerts/preferences")
def update_notification_preferences(
    payload: NotificationPreferenceUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    pref = _get_or_create_notif_pref(db, current_user.id)
    settings = get_settings()
    pref.forecast_alerts_enabled = payload.forecast_alerts_enabled
    pref.aqi_threshold = payload.aqi_threshold
    pref.pollutant_thresholds = payload.pollutant_thresholds
    pref.high_pollution_day_enabled = payload.high_pollution_day_enabled
    pref.forecast_shift_enabled = payload.forecast_shift_enabled
    pref.freshness_alert_enabled = payload.freshness_alert_enabled
    pref.personal_precaution_enabled = payload.personal_precaution_enabled
    # Only allow email delivery when SMTP provider is actually configured
    pref.email_enabled = bool(payload.email_enabled and settings.EMAIL_ENABLED)
    pref.cooldown_hours = payload.cooldown_hours
    db.commit()
    db.refresh(pref)
    return get_notification_preferences(db=db, current_user=current_user)


@router.get("/alerts/notifications")
def list_environmental_alerts(
    city_id: int | None = Query(default=None),
    limit: int = Query(default=40, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    stmt = (
        select(EnvironmentalAlert, City.name)
        .join(City, City.id == EnvironmentalAlert.city_id)
        .where((EnvironmentalAlert.user_id == current_user.id) | (EnvironmentalAlert.user_id.is_(None)))
        .order_by(EnvironmentalAlert.triggered_at.desc())
        .limit(limit)
    )
    if city_id is not None:
        stmt = stmt.where(EnvironmentalAlert.city_id == city_id)
    rows = db.execute(stmt).all()
    return {
        "items": [
            {
                "id": a.id,
                "city_id": a.city_id,
                "city_name": cname,
                "alert_type": a.alert_type,
                "severity": a.severity,
                "title": a.title,
                "message": a.message,
                "pollutant": a.pollutant,
                "predicted_value": a.predicted_value,
                "aqi_value": a.aqi_value,
                "forecast_issue_time": a.forecast_issue_time,
                "uncertainty_note": a.uncertainty_note,
                "is_read": a.is_read,
                "delivery_status": a.delivery_status,
                "triggered_at": a.triggered_at.isoformat(),
            }
            for a, cname in rows
        ]
    }


@router.post("/alerts/evaluate-forecasts")
def evaluate_forecast_alerts(
    city_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Evaluate 10-day forecast AQI/pollutant thresholds, significant shifts, and data freshness with cooldown deduplication."""
    pref = _get_or_create_notif_pref(db, current_user.id)
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max(1, pref.cooldown_hours))

    cities = [db.get(City, city_id)] if city_id else list(db.scalars(select(City)).all())
    cities = [c for c in cities if c is not None]

    evaluated = 0
    created = 0
    skipped_cooldown = 0

    def _emit_if_not_cooling(
        *,
        c_id: int,
        alert_type: str,
        severity: str,
        title: str,
        message: str,
        dedup_key: str,
        pollutant: str | None = None,
        predicted_value: float | None = None,
        aqi_value: float | None = None,
        forecast_issue_time: str | None = None,
        uncertainty_note: str | None = None,
    ) -> None:
        nonlocal created, skipped_cooldown
        recent = db.scalar(
            select(EnvironmentalAlert.id).where(
                EnvironmentalAlert.user_id == current_user.id,
                EnvironmentalAlert.dedup_key == dedup_key,
                EnvironmentalAlert.triggered_at >= cutoff,
            )
        )
        if recent is not None:
            skipped_cooldown += 1
            return
        db.add(
            EnvironmentalAlert(
                user_id=current_user.id,
                city_id=c_id,
                alert_type=alert_type,
                severity=severity,
                title=title,
                message=message,
                pollutant=pollutant,
                predicted_value=predicted_value,
                aqi_value=aqi_value,
                forecast_issue_time=forecast_issue_time,
                uncertainty_note=uncertainty_note,
                dedup_key=dedup_key,
                delivery_status="in_app_delivered",
            )
        )
        created += 1

    for city in cities:
        evaluated += 1
        # 1. Forecast AQI & pollutant threshold alerts
        if pref.forecast_alerts_enabled:
            runs = list(
                db.scalars(
                    select(ForecastRun)
                    .where(ForecastRun.city_id == city.id)
                    .order_by(ForecastRun.issued_at.desc())
                    .limit(6)
                ).all()
            )
            seen_pollutants: set[str] = set()
            for run in runs:
                if run.pollutant in seen_pollutants:
                    continue
                seen_pollutants.add(run.pollutant)
                vals = list(
                    db.scalars(
                        select(ForecastValue)
                        .where(ForecastValue.run_id == run.id)
                        .order_by(ForecastValue.horizon_days.asc())
                    ).all()
                )
                p_thresh = float((pref.pollutant_thresholds or {}).get(run.pollutant, 9999.0))
                for v in vals:
                    unc_note = (
                        f"80% conformal interval [{v.lower_bound}–{v.upper_bound} {v.unit}] "
                        f"(Day +{v.horizon_days} lead time — uncertainty increases at longer horizons)."
                    )
                    if pref.high_pollution_day_enabled and v.aqi is not None and v.aqi >= pref.aqi_threshold:
                        _emit_if_not_cooling(
                            c_id=city.id,
                            alert_type="forecast_high_aqi",
                            severity="high" if v.aqi >= 301 else "moderate",
                            title=f"{city.name}: Predicted AQI {int(round(v.aqi))} ({v.aqi_category}) on {v.forecast_valid_date.date().isoformat()}",
                            message=(
                                f"Direct 10-day forecast issued {run.issued_at.isoformat()} projects CPCB AQI {v.aqi} "
                                f"({v.aqi_category}) for {v.forecast_valid_date.date().isoformat()} (Day +{v.horizon_days})."
                            ),
                            dedup_key=f"fcst_aqi:{city.id}:{v.forecast_valid_date.date().isoformat()}",
                            pollutant=run.pollutant,
                            predicted_value=v.predicted_concentration,
                            aqi_value=v.aqi,
                            forecast_issue_time=run.issued_at.isoformat(),
                            uncertainty_note=unc_note,
                        )
                    elif v.predicted_concentration >= p_thresh:
                        _emit_if_not_cooling(
                            c_id=city.id,
                            alert_type="forecast_pollutant_threshold",
                            severity="moderate",
                            title=f"{city.name}: Forecast {run.pollutant} {v.predicted_concentration} {v.unit} exceeds {p_thresh}",
                            message=(
                                f"Forecast issued {run.issued_at.isoformat()} predicts {run.pollutant} reaching "
                                f"{v.predicted_concentration} {v.unit} on {v.forecast_valid_date.date().isoformat()}."
                            ),
                            dedup_key=f"fcst_pol:{city.id}:{run.pollutant}:{v.forecast_valid_date.date().isoformat()}",
                            pollutant=run.pollutant,
                            predicted_value=v.predicted_concentration,
                            aqi_value=v.aqi,
                            forecast_issue_time=run.issued_at.isoformat(),
                            uncertainty_note=unc_note,
                        )

        # 2. Data freshness alerts
        if pref.freshness_alert_enabled:
            st_ids = list(db.scalars(select(Station.id).where(Station.city_id == city.id)).all())
            latest_obs = (
                db.scalar(select(Observation.observed_at).where(Observation.station_id.in_(st_ids)).order_by(Observation.observed_at.desc()).limit(1))
                if st_ids
                else None
            )
            if latest_obs:
                dt = latest_obs.replace(tzinfo=timezone.utc) if latest_obs.tzinfo is None else latest_obs.astimezone(timezone.utc)
                age_hours = (datetime.now(timezone.utc) - dt).total_seconds() / 3600.0
                if age_hours > 48:
                    _emit_if_not_cooling(
                        c_id=city.id,
                        alert_type="data_freshness",
                        severity="low",
                        title=f"{city.name}: Ground observation feed is {age_hours:.0f}h old",
                        message=f"Latest persisted monitoring observation for {city.name} was recorded at {dt.isoformat()}.",
                        dedup_key=f"freshness:{city.id}:{dt.date().isoformat()}",
                        uncertainty_note="Stale ground observations reduce short-horizon forecast accuracy.",
                    )

    db.commit()
    return {"evaluated": evaluated, "created": created, "skipped_cooldown": skipped_cooldown}
