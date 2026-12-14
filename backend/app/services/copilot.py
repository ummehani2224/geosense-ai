from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import City, Hotspot, MLModel
from app.repositories.geo_repo import GeoRepository


PLATFORM_METHODOLOGY_SUMMARY = (
    "GeoSense AI estimates ground-level NO2 concentrations (ug/m3) on a 500 m metric grid by combining "
    "Sentinel-5P tropospheric NO2 column density (mol/m2), meteorological covariates (temperature, humidity, "
    "wind speed/direction, precipitation, boundary layer height), and geographic proxies (NDVI, elevation, road density, built-up index). "
    "Models are evaluated via station-grouped spatial cross-validation and chronological temporal holdout. "
    "Fine-grid estimates are model outputs with quantile uncertainty intervals, not native high-resolution satellite observations."
)


def _gather_readonly_context(db: Session, city_id: int | None, pollutant: str) -> tuple[dict[str, Any], list[dict[str, Any]], list[str]]:
    """Controlled read-only backend retrieval tools for GeoSense Copilot."""
    repo = GeoRepository(db)
    tools_used: list[str] = ["get_platform_methodology"]
    citations: list[dict[str, Any]] = [
        {"source": "GeoSense AI Scientific Methodology", "type": "documentation"}
    ]
    context: dict[str, Any] = {"methodology": PLATFORM_METHODOLOGY_SUMMARY}

    target_city = db.get(City, city_id) if city_id else db.scalar(select(City).order_by(City.id.asc()).limit(1))
    if target_city:
        tools_used.append("get_city_observations")
        obs, total = repo.get_observations(city_id=target_city.id, pollutant=pollutant.upper(), limit=200)
        vals = [o["concentration"] for o in obs]
        is_demo = any(o["data_provenance"] == "demonstration_synthetic" for o in obs)
        latest_ts = max((o["observed_at"].isoformat() for o in obs), default=None)
        context["city"] = {
            "id": target_city.id,
            "name": target_city.name,
            "state": target_city.state,
            "pollutant": pollutant.upper(),
            "observation_count": total,
            "mean_ug_m3": round(sum(vals) / len(vals), 2) if vals else None,
            "max_ug_m3": round(max(vals), 2) if vals else None,
            "latest_observed_at": latest_ts,
            "is_demonstration_data": is_demo,
        }
        citations.append(
            {
                "source": f"{target_city.name} Ground Observations ({'Synthetic Demo' if is_demo else 'Persisted'})",
                "timestamp": latest_ts,
                "record_count": total,
            }
        )

        tools_used.append("get_hotspots")
        hs = list(
            db.scalars(
                select(Hotspot).where(Hotspot.city_id == target_city.id).order_by(Hotspot.intensity.desc()).limit(5)
            ).all()
        )
        context["hotspots"] = [
            {"id": h.id, "intensity_ug_m3": h.intensity, "persistence": h.persistence, "detected_at": h.detected_at.isoformat()}
            for h in hs
        ]

    tools_used.append("get_model_registry")
    models = list(db.scalars(select(MLModel).where(MLModel.status == "ready").order_by(MLModel.training_date.desc()).limit(5)).all())
    context["models"] = [
        {
            "name": m.model_name,
            "type": m.model_type,
            "version": m.version,
            "mae": (m.evaluation_metrics or {}).get("mae"),
            "rmse": (m.evaluation_metrics or {}).get("rmse"),
            "r2": (m.evaluation_metrics or {}).get("r2"),
            "training_date": m.training_date.isoformat(),
        }
        for m in models
    ]
    if models:
        citations.append(
            {"source": f"Model Registry ({models[0].model_name} v{models[0].version})", "timestamp": models[0].training_date.isoformat()}
        )

    return context, citations, tools_used


def chat_with_copilot(
    db: Session,
    message: str,
    city_id: int | None = None,
    pollutant: str = "NO2",
    history: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Query Groq-compatible LLM strictly grounded on read-only backend context; disable gracefully if unconfigured."""
    settings = get_settings()
    context, citations, tools_used = _gather_readonly_context(db, city_id=city_id, pollutant=pollutant)

    if not settings.GROQ_ENABLED or not settings.GROQ_API_KEY:
        city_info = context.get("city")
        summary_lines = [
            "GeoSense Copilot LLM integration is currently disabled because `GROQ_ENABLED=false` or `GROQ_API_KEY` is not configured.",
            "Set `GROQ_ENABLED=true` and `GROQ_API_KEY` in `backend/.env` to enable conversational synthesis.",
        ]
        if city_info and city_info.get("mean_ug_m3") is not None:
            tag = " [Demonstration Synthetic Data]" if city_info.get("is_demonstration_data") else ""
            summary_lines.append(
                f"Persisted context for {city_info['name']}{tag}: mean {city_info['pollutant']} = {city_info['mean_ug_m3']} µg/m³ "
                f"(max {city_info['max_ug_m3']} µg/m³, {city_info['observation_count']} records, latest {city_info['latest_observed_at']})."
            )
        return {
            "status": "not_configured",
            "reply": "\n\n".join(summary_lines),
            "citations": citations,
            "tools_used": tools_used,
            "model": None,
        }

    system_prompt = (
        "You are GeoSense Copilot, a scientific environmental intelligence assistant. "
        "Rules: (1) Only state measurements, metrics, and timestamps present in the provided JSON context. "
        "(2) If data is missing or unavailable, explicitly say so and never invent values. "
        "(3) Always distinguish demonstration synthetic data from real observations. "
        "(4) Never claim an industrial facility caused a hotspot or equate SHAP importance with proof of causality. "
        "(5) Clearly distinguish satellite tropospheric NO2 column density (mol/m2) from estimated ground-level NO2 (ug/m3)."
    )
    messages: list[dict[str, str]] = [
        {"role": "system", "content": system_prompt},
        {"role": "system", "content": f"Verified read-only database context:\n{context}"},
    ]
    for turn in (history or [])[-6:]:
        if turn.get("role") in {"user", "assistant"} and turn.get("content"):
            messages.append({"role": turn["role"], "content": turn["content"][:1500]})
    messages.append({"role": "user", "content": message})

    try:
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(
                f"{settings.GROQ_BASE_URL.rstrip('/')}/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.GROQ_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.GROQ_MODEL,
                    "messages": messages,
                    "temperature": 0.2,
                    "max_tokens": 600,
                },
            )
        if resp.status_code == 429:
            return {
                "status": "rate_limited",
                "reply": "The configured LLM endpoint is currently rate-limited. Please retry shortly.",
                "citations": citations,
                "tools_used": tools_used,
                "model": settings.GROQ_MODEL,
            }
        resp.raise_for_status()
        reply_text = resp.json()["choices"][0]["message"]["content"]
        return {
            "status": "available",
            "reply": reply_text,
            "citations": citations,
            "tools_used": tools_used,
            "model": settings.GROQ_MODEL,
        }
    except Exception as exc:
        return {
            "status": "temporarily_unavailable",
            "reply": f"GeoSense Copilot could not reach the configured LLM provider: {exc}",
            "citations": citations,
            "tools_used": tools_used,
            "model": settings.GROQ_MODEL,
        }
