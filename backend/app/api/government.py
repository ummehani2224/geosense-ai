"""Government Environmental Intelligence & Mitigation Action Plan API endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.nodes import (
    run_environmental_analysis_agent,
    run_forecast_intelligence_agent,
    run_government_policy_agent,
    run_rag_research_agent,
)
from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models import City, MitigationActionPlan, PolicyRecommendation, User, UserRole

router = APIRouter(prefix="/government", tags=["Government Environmental Intelligence"])


class CreateActionPlanRequest(BaseModel):
    city_id: int
    title: str | None = Field(default=None, max_length=240)
    pollutant: str = Field(default="NO2")


class UpdateActionStatusRequest(BaseModel):
    status: Literal["proposed", "planned", "in_progress", "completed"]


def _serialize_rec(r: PolicyRecommendation) -> dict[str, Any]:
    return {
        "id": r.id,
        "city_id": r.city_id,
        "action_plan_id": r.action_plan_id,
        "category": r.category,
        "horizon_tier": r.horizon_tier,
        "recommended_action": r.recommended_action,
        "problem_addressed": r.problem_addressed,
        "supporting_evidence": r.supporting_evidence,
        "responsible_authority": r.responsible_authority,
        "priority_level": r.priority_level,
        "timeframe": r.timeframe,
        "performance_indicator": r.performance_indicator,
        "citations": r.citations or [],
        "limitations": r.limitations,
        "status": r.status,
        "updated_at": r.updated_at.isoformat() if r.updated_at else r.created_at.isoformat(),
    }


def _ensure_city_recommendations(
    db: Session,
    *,
    city: City,
    pollutant: str,
) -> tuple[Any, Any, Any, list[PolicyRecommendation]]:
    env_out = run_environmental_analysis_agent(db, city_id=city.id, pollutant=pollutant)
    fcst_out = run_forecast_intelligence_agent(db, city_id=city.id, pollutant=pollutant, horizon_days=10)
    rag_out = run_rag_research_agent(db, city=city, pollutant=pollutant, report_type="government")
    gov_out = run_government_policy_agent(
        city=city, env_analysis=env_out, forecast_intel=fcst_out, rag_research=rag_out
    )

    existing = list(
        db.scalars(
            select(PolicyRecommendation)
            .where(PolicyRecommendation.city_id == city.id)
            .order_by(PolicyRecommendation.id.asc())
        ).all()
    )
    if not existing:
        for rec in gov_out.recommendations:
            row = PolicyRecommendation(
                city_id=city.id,
                category=rec.category,
                horizon_tier=rec.horizon_tier,
                recommended_action=rec.recommended_action,
                problem_addressed=rec.problem_addressed,
                supporting_evidence=rec.supporting_evidence,
                responsible_authority=rec.responsible_authority,
                priority_level=rec.priority_level,
                timeframe=rec.timeframe,
                performance_indicator=rec.performance_indicator,
                citations=rec.citations,
                limitations=rec.limitations,
                status="proposed",
            )
            db.add(row)
            existing.append(row)
        db.commit()
        for row in existing:
            db.refresh(row)

    return env_out, fcst_out, gov_out, existing


@router.get("/analysis")
def get_government_analysis(
    city_id: int = Query(...),
    pollutant: str = Query(default="NO2"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, Any]:
    city = db.get(City, city_id)
    if not city:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="City not found.")

    env_out, fcst_out, gov_out, recs = _ensure_city_recommendations(db, city=city, pollutant=pollutant)
    return {
        "city_id": city.id,
        "city_name": city.name,
        "state": city.state,
        "jurisdiction_grap_applicable": gov_out.jurisdiction_grap_applicable,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "llm_status": gov_out.llm_status,
        "legal_disclaimer": gov_out.legal_disclaimer,
        "ai_synthesis": gov_out.ai_synthesis,
        "current_statistics": {
            "aqi": env_out.current_aqi,
            "observed_means": env_out.observed_pollutant_means,
            "station_count": env_out.station_count,
            "hotspot_count": env_out.hotspot_count,
            "latest_observed_at": env_out.latest_observed_at,
            "is_demonstration_data": env_out.is_demonstration_data,
        },
        "forecast_overview": {
            "status": fcst_out.status,
            "issued_at": fcst_out.issued_at,
            "model_version": fcst_out.model_version,
            "trend_direction": fcst_out.trend_direction,
            "high_risk_periods": fcst_out.high_risk_periods,
            "daily_forecasts": fcst_out.daily_forecasts,
        },
        "priority_hotspots": gov_out.priority_hotspots,
        "monitoring_coverage_gaps": gov_out.monitoring_coverage_gaps,
        "recommendations": [_serialize_rec(r) for r in recs],
        "citations": [c.model_dump() for c in gov_out.citations],
    }


@router.get("/recommendations")
def list_government_recommendations(
    city_id: int = Query(...),
    horizon_tier: str | None = Query(default=None),
    category: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, Any]:
    city = db.get(City, city_id)
    if not city:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="City not found.")

    existing = list(
        db.scalars(select(PolicyRecommendation).where(PolicyRecommendation.city_id == city_id)).all()
    )
    if not existing:
        _, _, _, existing = _ensure_city_recommendations(db, city=city, pollutant="NO2")

    filtered = existing
    if horizon_tier:
        filtered = [r for r in filtered if r.horizon_tier == horizon_tier]
    if category:
        filtered = [r for r in filtered if category.lower() in r.category.lower()]

    return {"items": [_serialize_rec(r) for r in filtered], "total": len(filtered)}


@router.post("/action-plan", status_code=status.HTTP_201_CREATED)
def create_government_action_plan(
    payload: CreateActionPlanRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ANALYST, UserRole.RESEARCHER, UserRole.ADMIN)),
) -> dict[str, Any]:
    city = db.get(City, payload.city_id)
    if not city:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="City not found.")

    env_out = run_environmental_analysis_agent(db, city_id=city.id, pollutant=payload.pollutant)
    fcst_out = run_forecast_intelligence_agent(db, city_id=city.id, pollutant=payload.pollutant, horizon_days=10)
    rag_out = run_rag_research_agent(db, city=city, pollutant=payload.pollutant, report_type="government")
    gov_out = run_government_policy_agent(
        city=city, env_analysis=env_out, forecast_intel=fcst_out, rag_research=rag_out
    )

    plan = MitigationActionPlan(
        city_id=city.id,
        created_by_id=current_user.id,
        forecast_run_id=fcst_out.run_id,
        title=payload.title or f"{city.name} Air Quality Mitigation Action Plan ({datetime.now(timezone.utc).date().isoformat()})",
        summary=fcst_out.narrative_summary,
        status="draft",
    )
    db.add(plan)
    db.flush()

    created_recs: list[PolicyRecommendation] = []
    for rec in gov_out.recommendations:
        row = PolicyRecommendation(
            city_id=city.id,
            action_plan_id=plan.id,
            category=rec.category,
            horizon_tier=rec.horizon_tier,
            recommended_action=rec.recommended_action,
            problem_addressed=rec.problem_addressed,
            supporting_evidence=rec.supporting_evidence,
            responsible_authority=rec.responsible_authority,
            priority_level=rec.priority_level,
            timeframe=rec.timeframe,
            performance_indicator=rec.performance_indicator,
            citations=rec.citations,
            limitations=rec.limitations,
            status="proposed",
        )
        db.add(row)
        created_recs.append(row)

    db.commit()
    db.refresh(plan)
    for row in created_recs:
        db.refresh(row)

    return {
        "action_plan_id": plan.id,
        "city_id": city.id,
        "title": plan.title,
        "status": plan.status,
        "created_at": plan.created_at.isoformat(),
        "recommendations_count": len(created_recs),
        "recommendations": [_serialize_rec(r) for r in created_recs],
    }


@router.patch("/actions/{action_id}")
def update_action_status(
    action_id: int,
    payload: UpdateActionStatusRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ANALYST, UserRole.RESEARCHER, UserRole.ADMIN)),
) -> dict[str, Any]:
    rec = db.get(PolicyRecommendation, action_id)
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy recommendation action not found.")
    rec.status = payload.status
    rec.updated_by_id = current_user.id
    db.commit()
    db.refresh(rec)
    return _serialize_rec(rec)
