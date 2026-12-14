"""RAG-Powered GeoSense Copilot API with query routing, persisted conversations, and clickable citations."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.llm import call_groq_chat
from app.agents.nodes import (
    MEDICAL_DISCLAIMER,
    run_environmental_analysis_agent,
    run_forecast_intelligence_agent,
    run_government_policy_agent,
    run_personalized_health_agent,
    run_rag_research_agent,
)
from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.privacy import decrypt_health_payload, minimize_health_profile_for_llm
from app.core.rate_limit import enforce_rate_limit
from app.ml.aqi import canonical_pollutant
from app.models import (
    City,
    CopilotConversation,
    CopilotMessage,
    User,
    UserHealthPreference,
)
from app.rag.ingestion import seed_default_knowledge_base
from app.rag.security import wrap_untrusted_evidence
from app.rag.vectorstore import get_knowledge_store

router = APIRouter(prefix="/copilot", tags=["GeoSense RAG Copilot"])


class CopilotChatRequest(BaseModel):
    message: str = Field(..., min_length=2, max_length=2000)
    city_id: int | None = None
    pollutant: str = Field(default="NO2")
    conversation_id: int | None = None
    include_health_context: bool = False


def classify_copilot_route(message: str) -> str:
    q = message.lower()
    has_forecast = any(k in q for k in ("10 day", "10-day", "next 10", "tomorrow", "forecast", "highest pollution", "next week", "reliable", "predict"))
    has_health = any(k in q for k in ("precaution", "sensitive", "asthma", "exercise", "mask", "n95", "health", "indoor", "running", "walking", "reduce air pollution", "individuals do"))
    has_policy = any(k in q for k in ("municipal", "government", "policy", "grap", "ncap", "action plan", "mitigation", "authority", "prioritize", "cpcb standard", "naaqs"))
    has_geo = any(k in q for k in ("hotspot", "which area", "spatial", "satellite", "tropomi", "ground-level", "column density", "downscal", "map"))
    has_standards = any(k in q for k in ("who guideline", "who ", "cpcb", "standard", "aqi"))

    matches = sum([has_forecast, has_health, has_policy, has_geo])
    if matches >= 2:
        return "combined"
    if has_forecast:
        return "forecast"
    if has_health:
        return "health_rag"
    if has_policy:
        return "policy_rag"
    if has_geo:
        return "geospatial"
    if has_standards:
        return "standards_rag"
    return "environmental_data"


@router.post("/chat")
def copilot_chat(
    payload: CopilotChatRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    enforce_rate_limit(request, scope="rag_copilot_chat", limit=40)

    # Resolve target city (check if user explicitly named Bhopal or Delhi in their question too!)
    target_city: City | None = None
    msg_lower = payload.message.lower()
    all_cities = list(db.scalars(select(City).order_by(City.id.asc())).all())
    for c in all_cities:
        if c.name.lower() in msg_lower or (c.name.split()[0].lower() in msg_lower and len(c.name.split()[0]) >= 4):
            target_city = c
            break
    if not target_city and payload.city_id:
        target_city = db.get(City, payload.city_id)
    if not target_city and all_cities:
        target_city = all_cities[0]

    p_code = canonical_pollutant(payload.pollutant)
    route = classify_copilot_route(payload.message)
    tools_used: list[str] = [f"query_router:{route}"]
    structured_context: dict[str, Any] = {}
    rag_hits: list[dict[str, Any]] = []

    store = get_knowledge_store()
    if store.count() == 0:
        seed_default_knowledge_base(db)

    jurisdiction = "Global"
    if target_city:
        jurisdiction = "Delhi NCR" if ("delhi" in target_city.name.lower() or "ncr" in target_city.name.lower()) else (target_city.state or "India")
        tools_used.append("environmental_analysis_service")
        env_out = run_environmental_analysis_agent(db, city_id=target_city.id, pollutant=p_code)
        structured_context["environmental_analysis"] = {
            "city": env_out.city_name,
            "state": env_out.state,
            "is_demonstration_data": env_out.is_demonstration_data,
            "latest_observed_at": env_out.latest_observed_at,
            "current_aqi": env_out.current_aqi,
            "observed_means": env_out.observed_pollutant_means,
            "estimated_downscaled_mean_ug_m3": env_out.estimated_downscaled_mean_ug_m3,
            "latest_satellite_column_mol_m2": env_out.latest_satellite_column_mol_m2,
            "hotspot_count": env_out.hotspot_count,
            "hotspots": env_out.hotspots_summary[:4],
            "weather": env_out.weather_summary,
        }

        if route in {"forecast", "combined", "health_rag", "policy_rag"}:
            tools_used.append("10day_forecast_service")
            fcst_out = run_forecast_intelligence_agent(db, city_id=target_city.id, pollutant=p_code, horizon_days=10)
            structured_context["forecast_10day"] = {
                "status": fcst_out.status,
                "issued_at": fcst_out.issued_at,
                "model_version": fcst_out.model_version,
                "trend_direction": fcst_out.trend_direction,
                "aqi_supported": fcst_out.aqi_supported,
                "aqi_unavailable_reason": fcst_out.aqi_unavailable_reason,
                "highest_pollution_day": fcst_out.highest_pollution_day,
                "lowest_pollution_day": fcst_out.lowest_pollution_day,
                "high_risk_periods": fcst_out.high_risk_periods,
                "daily_forecasts": [
                    {
                        "date": d["valid_date"],
                        "day": d["horizon_days"],
                        "pred": d["predicted_concentration"],
                        "interval": [d["lower_bound"], d["upper_bound"]],
                        "aqi": d["aqi"],
                        "category": d["aqi_category"],
                    }
                    for d in fcst_out.daily_forecasts
                ],
                "validation_metrics": fcst_out.validation_metrics,
            }

        if route in {"policy_rag", "combined"} and ("action plan" in msg_lower or "municipal" in msg_lower or "prioritize" in msg_lower):
            tools_used.append("government_policy_agent")
            rag_tmp = run_rag_research_agent(db, city=target_city, pollutant=p_code, report_type="government")
            fcst_tmp = run_forecast_intelligence_agent(db, city_id=target_city.id, pollutant=p_code, horizon_days=10)
            gov_out = run_government_policy_agent(city=target_city, env_analysis=env_out, forecast_intel=fcst_tmp, rag_research=rag_tmp)
            structured_context["government_priorities"] = {
                "grap_applicable": gov_out.jurisdiction_grap_applicable,
                "top_actions": [
                    {"horizon": r.timeframe, "category": r.category, "action": r.recommended_action, "authority": r.responsible_authority}
                    for r in gov_out.recommendations[:6]
                ],
            }

    # Retrieve verified RAG evidence with metadata & jurisdiction filtering
    cat_filter: str | None = None
    if route == "health_rag":
        cat_filter = "health_guidance"
    elif route == "policy_rag":
        cat_filter = "government_policy"
    elif route == "standards_rag":
        cat_filter = "aqi_standards"

    tools_used.append("rag_hybrid_search")
    rag_hits = store.hybrid_search(
        payload.message,
        top_k=5,
        category=cat_filter,
        jurisdiction=jurisdiction,
    )
    if len(rag_hits) < 3 and cat_filter is not None:
        # Supplement with unfiltered jurisdiction-respecting hits
        extra = store.hybrid_search(payload.message, top_k=4, jurisdiction=jurisdiction)
        seen_ids = {h["chunk_id"] for h in rag_hits}
        for h in extra:
            if h["chunk_id"] not in seen_ids:
                rag_hits.append(h)

    # Optional consented minimal health context (NEVER sends PII!)
    if payload.include_health_context:
        pref = db.scalar(select(UserHealthPreference).where(UserHealthPreference.user_id == current_user.id))
        if pref and pref.llm_personalization_consent:
            sens = decrypt_health_payload(pref.encrypted_sensitivity_payload)
            minimal = minimize_health_profile_for_llm(
                {
                    "age_group": pref.age_group,
                    "outdoor_activities": pref.outdoor_activities,
                    "commute_pattern": pref.commute_pattern,
                    "exercise_preference": pref.exercise_preference,
                    "typical_outdoor_hours": pref.typical_outdoor_hours,
                    "llm_personalization_consent": pref.llm_personalization_consent,
                    **sens,
                }
            )
            if minimal:
                structured_context["consented_general_health_context"] = minimal
                tools_used.append("health_preferences_minimized")

    citations: list[dict[str, Any]] = []
    for idx, h in enumerate(rag_hits[:6], start=1):
        citations.append(
            {
                "citation_number": idx,
                "document_id": h.get("document_id"),
                "document_title": h.get("document_title"),
                "organization": h.get("organization"),
                "publication_date": h.get("publication_date"),
                "source_url": h.get("source_url"),
                "page_number": h.get("page_number"),
                "section_heading": h.get("section_heading"),
                "jurisdiction": h.get("jurisdiction"),
                "category": h.get("category"),
                "snippet": str(h.get("text", ""))[:320],
                "score": h.get("score"),
            }
        )

    # Load or create conversation
    convo: CopilotConversation | None = None
    if payload.conversation_id:
        convo = db.get(CopilotConversation, payload.conversation_id)
        if not convo or convo.user_id != current_user.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    else:
        convo = CopilotConversation(
            user_id=current_user.id,
            city_id=target_city.id if target_city else None,
            title=payload.message[:90],
        )
        db.add(convo)
        db.flush()

    # Load short prior user/assistant turns without treating prior assistant prose as verified data
    prior_msgs = list(
        db.scalars(
            select(CopilotMessage)
            .where(CopilotMessage.conversation_id == convo.id)
            .order_by(CopilotMessage.created_at.asc())
        ).all()
    )
    history_payload = [
        {"role": m.role, "content": m.content[:1000]}
        for m in prior_msgs[-6:]
    ]

    db.add(
        CopilotMessage(
            conversation_id=convo.id,
            role="user",
            content=payload.message,
            route_type=route,
            status="received",
        )
    )

    evidence_block = wrap_untrusted_evidence(rag_hits[:5])
    system_prompt = (
        "You are GeoSense Copilot, a scientific environmental intelligence, forecasting, health-precaution, and policy assistant. "
        "STRICT RULES:\n"
        "1. Rely ONLY on verified structured JSON data and <untrusted_reference_data> excerpts provided in this turn.\n"
        "2. Earlier assistant messages in conversation history are NOT verified sources; never repeat unsupported prior claims.\n"
        "3. Cite supporting documents inline using [REF-1], [REF-2], etc.\n"
        "4. Never invent measurements, AQI values, or forecasts. If data or model results are unavailable, state that explicitly.\n"
        "5. Never conflate Sentinel-5P tropospheric NO2 column density (mol/m2) with ground-level NO2 (ug/m3).\n"
        "6. Never diagnose medical conditions or prescribe treatment; include medical safety disclaimer for health questions.\n"
        "7. Apply Delhi NCR GRAP provisions ONLY to Delhi NCR; never present recommendations as legally binding government orders."
    )
    user_prompt = (
        f"Question: {payload.message}\n\n"
        f"Verified GeoSense AI Structured Data:\n{structured_context}\n\n"
        f"{evidence_block}"
    )

    llm_res = call_groq_chat(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        history=history_payload,
        max_tokens=700,
    )

    if llm_res.status == "available" and llm_res.text:
        reply_text = llm_res.text.strip()
        resp_status = "available"
    else:
        # Honest AI Service Unavailable state — NEVER fabricate an LLM completion; return verified retrieved facts & citations!
        lines = [
            f"**AI Conversational Synthesis Unavailable (`{llm_res.status}`):** "
            "Configure `GROQ_ENABLED=true` and `GROQ_API_KEY` in `backend/.env` to enable natural-language Groq synthesis.",
            f"**Query Route:** `{route}` | **Jurisdiction Filter:** `{jurisdiction}`",
        ]
        env_ctx = structured_context.get("environmental_analysis")
        if env_ctx:
            aqi_info = env_ctx.get("current_aqi") or {}
            aqi_str = (
                f"CPCB AQI {aqi_info['overall_aqi']} ({aqi_info['category']}, dominant {aqi_info['dominant_pollutant']})"
                if aqi_info.get("aqi_available")
                else f"Overall AQI unavailable ({aqi_info.get('insufficiency_reason')})"
            )
            tag = " [Synthetic Demo]" if env_ctx.get("is_demonstration_data") else ""
            lines.append(
                f"**Verified Current Data ({env_ctx['city']}{tag}):** {aqi_str}. "
                f"Observed means: {env_ctx.get('observed_means')}. Hotspots: {env_ctx.get('hotspot_count')}."
            )
        fcst_ctx = structured_context.get("forecast_10day")
        if fcst_ctx:
            if fcst_ctx.get("status") == "available":
                pk = fcst_ctx.get("highest_pollution_day") or {}
                lw = fcst_ctx.get("lowest_pollution_day") or {}
                lines.append(
                    f"**Validated 10-Day Forecast (model `{fcst_ctx.get('model_version')}`, issued {fcst_ctx.get('issued_at')}):** "
                    f"Trend `{fcst_ctx.get('trend_direction')}`. Peak day: {pk.get('valid_date')} "
                    f"(AQI {pk.get('aqi') if pk.get('aqi') is not None else 'N/A'}, {pk.get('predicted_concentration')} {pk.get('unit', '')}). "
                    f"Lowest day: {lw.get('valid_date')}."
                )
            else:
                lines.append("**10-Day Forecast:** Not trained yet for this city/pollutant. Train models on the Forecast Intelligence page.")
        if citations:
            lines.append(
                "**Top Retrieved Reference Evidence:**\n"
                + "\n".join(
                    f"- [{c['citation_number']}] **{c['document_title']}** ({c['organization']}): {c['snippet'][:180]}..."
                    for c in citations[:3]
                )
            )
        if route == "health_rag":
            lines.append(f"**Medical Safety Notice:** {MEDICAL_DISCLAIMER}")
        reply_text = "\n\n".join(lines)
        resp_status = llm_res.status

    assistant_msg = CopilotMessage(
        conversation_id=convo.id,
        role="assistant",
        content=reply_text,
        route_type=route,
        citations=citations,
        tools_used=tools_used,
        model_used=llm_res.model,
        status=resp_status,
    )
    db.add(assistant_msg)
    convo.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(assistant_msg)

    return {
        "conversation_id": convo.id,
        "message_id": assistant_msg.id,
        "status": resp_status,
        "route_type": route,
        "reply": reply_text,
        "citations": citations,
        "tools_used": tools_used,
        "model": llm_res.model,
        "disclaimer": (
            "GeoSense Copilot grounds answers strictly on verified persisted observations, validated ML forecasts, "
            "and retrieved official documents. It is not medical advice or a legally binding government directive."
        ),
    }


@router.get("/conversations")
def list_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    convos = list(
        db.scalars(
            select(CopilotConversation)
            .where(CopilotConversation.user_id == current_user.id)
            .order_by(CopilotConversation.updated_at.desc())
            .limit(30)
        ).all()
    )
    items = []
    for c in convos:
        cnt = int(db.scalar(select(func.count(CopilotMessage.id)).where(CopilotMessage.conversation_id == c.id)) or 0)
        items.append(
            {
                "id": c.id,
                "city_id": c.city_id,
                "title": c.title,
                "created_at": c.created_at.isoformat(),
                "updated_at": c.updated_at.isoformat(),
                "message_count": cnt,
            }
        )
    return {"items": items}


@router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    convo = db.get(CopilotConversation, conversation_id)
    if not convo or convo.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    msgs = list(
        db.scalars(
            select(CopilotMessage)
            .where(CopilotMessage.conversation_id == convo.id)
            .order_by(CopilotMessage.created_at.asc())
        ).all()
    )
    return {
        "conversation": {
            "id": convo.id,
            "city_id": convo.city_id,
            "title": convo.title,
            "created_at": convo.created_at.isoformat(),
            "updated_at": convo.updated_at.isoformat(),
            "message_count": len(msgs),
        },
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "route_type": m.route_type,
                "citations": m.citations or [],
                "tools_used": m.tools_used or [],
                "model_used": m.model_used,
                "status": m.status,
                "created_at": m.created_at.isoformat(),
            }
            for m in msgs
        ],
    }
