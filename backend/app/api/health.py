"""Personalized Environmental Health Preferences & Advisory API endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.nodes import (
    run_environmental_analysis_agent,
    run_forecast_intelligence_agent,
    run_personalized_health_agent,
    run_rag_research_agent,
)
from app.api.deps import get_current_user
from app.core.cache import cache_service
from app.core.database import get_db
from app.core.privacy import decrypt_health_payload, encrypt_health_payload
from app.models import City, User, UserHealthPreference

router = APIRouter(prefix="/health", tags=["Personal Health Advisory"])


class HealthPreferenceUpdateRequest(BaseModel):
    age_group: str | None = Field(default=None, max_length=40)
    preferred_city_id: int | None = None
    preferred_locality: str | None = Field(default=None, max_length=150)
    outdoor_activities: list[str] = Field(default_factory=list)
    commute_pattern: str | None = Field(default=None, max_length=80)
    exercise_preference: str | None = Field(default=None, max_length=80)
    typical_outdoor_hours: float | None = Field(default=None, ge=0.0, le=24.0)
    respiratory_sensitivity: bool = False
    asthma_or_respiratory_condition: bool = False
    cardiovascular_sensitivity: bool = False
    pregnancy_disclosed: bool = False
    llm_personalization_consent: bool = False


def _serialize_pref(pref: UserHealthPreference | None) -> dict[str, Any]:
    if not pref:
        return {
            "configured": False,
            "age_group": None,
            "preferred_city_id": None,
            "preferred_locality": None,
            "outdoor_activities": [],
            "commute_pattern": None,
            "exercise_preference": None,
            "typical_outdoor_hours": None,
            "respiratory_sensitivity": False,
            "asthma_or_respiratory_condition": False,
            "cardiovascular_sensitivity": False,
            "pregnancy_disclosed": False,
            "llm_personalization_consent": False,
            "updated_at": None,
        }
    sensitive = decrypt_health_payload(pref.encrypted_sensitivity_payload)
    return {
        "configured": True,
        "age_group": pref.age_group,
        "preferred_city_id": pref.preferred_city_id,
        "preferred_locality": pref.preferred_locality,
        "outdoor_activities": list(pref.outdoor_activities or []),
        "commute_pattern": pref.commute_pattern,
        "exercise_preference": pref.exercise_preference,
        "typical_outdoor_hours": pref.typical_outdoor_hours,
        "respiratory_sensitivity": bool(sensitive.get("respiratory_sensitivity", False)),
        "asthma_or_respiratory_condition": bool(sensitive.get("asthma_or_respiratory_condition", False)),
        "cardiovascular_sensitivity": bool(sensitive.get("cardiovascular_sensitivity", False)),
        "pregnancy_disclosed": bool(sensitive.get("pregnancy_disclosed", False)),
        "llm_personalization_consent": bool(pref.llm_personalization_consent),
        "updated_at": pref.updated_at.isoformat() if pref.updated_at else None,
    }


@router.get("/preferences")
def get_health_preferences(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    pref = db.scalar(select(UserHealthPreference).where(UserHealthPreference.user_id == current_user.id))
    return _serialize_pref(pref)


@router.put("/preferences")
def upsert_health_preferences(
    payload: HealthPreferenceUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    if payload.preferred_city_id is not None and not db.get(City, payload.preferred_city_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preferred city not found.")

    pref = db.scalar(select(UserHealthPreference).where(UserHealthPreference.user_id == current_user.id))
    encrypted = encrypt_health_payload(
        {
            "respiratory_sensitivity": payload.respiratory_sensitivity,
            "asthma_or_respiratory_condition": payload.asthma_or_respiratory_condition,
            "cardiovascular_sensitivity": payload.cardiovascular_sensitivity,
            "pregnancy_disclosed": payload.pregnancy_disclosed,
        }
    )

    if not pref:
        pref = UserHealthPreference(
            user_id=current_user.id,
            age_group=payload.age_group,
            preferred_city_id=payload.preferred_city_id,
            preferred_locality=payload.preferred_locality,
            outdoor_activities=payload.outdoor_activities[:10],
            commute_pattern=payload.commute_pattern,
            exercise_preference=payload.exercise_preference,
            typical_outdoor_hours=payload.typical_outdoor_hours,
            encrypted_sensitivity_payload=encrypted,
            llm_personalization_consent=payload.llm_personalization_consent,
        )
        db.add(pref)
    else:
        pref.age_group = payload.age_group
        pref.preferred_city_id = payload.preferred_city_id
        pref.preferred_locality = payload.preferred_locality
        pref.outdoor_activities = payload.outdoor_activities[:10]
        pref.commute_pattern = payload.commute_pattern
        pref.exercise_preference = payload.exercise_preference
        pref.typical_outdoor_hours = payload.typical_outdoor_hours
        pref.encrypted_sensitivity_payload = encrypted
        pref.llm_personalization_consent = payload.llm_personalization_consent

    db.commit()
    db.refresh(pref)
    # Invalidate ONLY this user's personalized advisory cache
    cache_service.invalidate_prefix(f"health_advisory:user_id={current_user.id}")
    return _serialize_pref(pref)


@router.delete("/preferences", status_code=status.HTTP_204_NO_CONTENT)
def delete_health_preferences(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    pref = db.scalar(select(UserHealthPreference).where(UserHealthPreference.user_id == current_user.id))
    if pref:
        db.delete(pref)
        db.commit()
    cache_service.invalidate_prefix(f"health_advisory:user_id={current_user.id}")


@router.get("/advisory")
def get_health_advisory(
    city_id: int = Query(...),
    pollutant: str = Query(default="NO2"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    city = db.get(City, city_id)
    if not city:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="City not found.")

    pref = db.scalar(select(UserHealthPreference).where(UserHealthPreference.user_id == current_user.id))
    profile = _serialize_pref(pref)

    # Strictly user-isolated cache key (NEVER share personalized advisories across users!)
    cache_key = cache_service.build_key(
        f"health_advisory:user_id={current_user.id}",
        city_id=city_id,
        pollutant=pollutant.upper(),
        pref_updated=profile.get("updated_at") or "none",
    )
    cached = cache_service.get_json(cache_key)
    if cached:
        return cached

    env_out = run_environmental_analysis_agent(db, city_id=city_id, pollutant=pollutant)
    fcst_out = run_forecast_intelligence_agent(db, city_id=city_id, pollutant=pollutant, horizon_days=10)
    rag_out = run_rag_research_agent(db, city=city, pollutant=pollutant, report_type="personal")
    health_out = run_personalized_health_agent(
        env_analysis=env_out,
        forecast_intel=fcst_out,
        rag_research=rag_out,
        health_profile=profile,
    )

    result = {
        "city_id": city.id,
        "city_name": city.name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "data_freshness": env_out.latest_observed_at,
        "is_demonstration_data": env_out.is_demonstration_data,
        "llm_status": health_out.llm_status,
        "medical_disclaimer": health_out.medical_disclaimer,
        "urgent_care_notice": health_out.urgent_care_notice,
        "current_conditions": {
            "aqi": env_out.current_aqi,
            "observed_means": env_out.observed_pollutant_means,
            "weather": env_out.weather_summary,
            "freshness_warning": env_out.data_freshness_warning,
        },
        "daily_precautions": [d.model_dump() for d in health_out.daily_precautions],
        "indoor_air_guidance": health_out.indoor_air_guidance,
        "mask_guidance": health_out.mask_guidance,
        "personal_exposure_tips": health_out.personal_exposure_tips,
        "emission_reduction_actions": health_out.emission_reduction_actions,
        "ai_synthesis": health_out.ai_synthesis,
        "citations": [c.model_dump() for c in health_out.citations],
    }
    cache_service.set_json(cache_key, result, ttl_seconds=180)
    return result
