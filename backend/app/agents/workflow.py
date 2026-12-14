"""Stateful 12-Node LangGraph Multi-Agent Environmental Intelligence Workflow.

Nodes:
1.  request_validation
2.  environmental_data_retrieval
3.  forecast_retrieval
4.  environmental_analysis_agent  (Agent 1)
5.  forecast_intelligence_agent   (Agent 2)
6.  rag_research_agent            (Agent 3)
7.  health_advisory_agent         (Agent 4 — conditional: personal & comprehensive only)
8.  government_policy_agent       (Agent 5 — conditional: government & comprehensive only)
9.  master_report_agent           (Agent 6)
10. citation_consistency_validation
11. report_persistence
12. pdf_generation

Conditional routing ensures:
- Personal reports skip Government Policy Agent unless explicitly requested.
- Government reports NEVER load user health preferences or execute the Health Advisory Agent.
- Agent failures are isolated so completed sections are preserved and failed sections are clearly marked unavailable.
"""

from __future__ import annotations

from datetime import datetime, timezone
import time
from typing import Any, TypedDict
import uuid

from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.nodes import (
    run_environmental_analysis_agent,
    run_forecast_intelligence_agent,
    run_government_policy_agent,
    run_master_report_agent,
    run_personalized_health_agent,
    run_rag_research_agent,
)
from app.agents.schemas import (
    EnvironmentalAnalysisOutput,
    ForecastIntelligenceOutput,
    GovernmentPolicyOutput,
    MasterReportOutput,
    PersonalizedHealthOutput,
    RAGResearchOutput,
)
from app.core.privacy import decrypt_health_payload
from app.ml.aqi import canonical_pollutant
from app.models import (
    AIReport,
    AIReportCitation,
    AIReportSection,
    AgentExecutionLog,
    City,
    UserHealthPreference,
)
from app.services.ai_report_pdf import generate_ai_report_pdf


class WorkflowState(TypedDict, total=False):
    workflow_run_id: str
    city_id: int
    user_id: int | None
    report_type: str  # personal | government | comprehensive
    pollutant: str
    observation_date: str | None
    forecast_horizon_days: int
    included_sections: list[str] | None
    include_personal_preferences: bool
    started_at_perf: float

    # Intermediate state
    city_name: str
    city_state: str
    health_profile: dict[str, Any] | None
    env_ready: bool
    forecast_ready: bool

    # Agent outputs (serialized dicts for clean LangGraph state)
    env_analysis: dict[str, Any] | None
    forecast_intel: dict[str, Any] | None
    rag_research: dict[str, Any] | None
    health_output: dict[str, Any] | None
    gov_output: dict[str, Any] | None
    master_report: dict[str, Any] | None

    validation_report: dict[str, Any]
    report_id: int | None
    pdf_path: str | None
    logs: list[dict[str, Any]]
    errors: list[str]


def _load_user_health_profile(db: Session, user_id: int | None) -> dict[str, Any] | None:
    if not user_id:
        return None
    pref = db.scalar(select(UserHealthPreference).where(UserHealthPreference.user_id == user_id))
    if not pref:
        return {"configured": False}
    sensitive = decrypt_health_payload(pref.encrypted_sensitivity_payload)
    return {
        "configured": True,
        "age_group": pref.age_group,
        "preferred_city_id": pref.preferred_city_id,
        "preferred_locality": pref.preferred_locality,
        "outdoor_activities": pref.outdoor_activities or [],
        "commute_pattern": pref.commute_pattern,
        "exercise_preference": pref.exercise_preference,
        "typical_outdoor_hours": pref.typical_outdoor_hours,
        "respiratory_sensitivity": bool(sensitive.get("respiratory_sensitivity", False)),
        "asthma_or_respiratory_condition": bool(sensitive.get("asthma_or_respiratory_condition", False)),
        "cardiovascular_sensitivity": bool(sensitive.get("cardiovascular_sensitivity", False)),
        "pregnancy_disclosed": bool(sensitive.get("pregnancy_disclosed", False)),
        "llm_personalization_consent": bool(pref.llm_personalization_consent),
    }


def _record_log(
    state: WorkflowState,
    *,
    agent_name: str,
    status: str,
    t0: float,
    error_message: str | None = None,
    output_summary: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    logs = list(state.get("logs") or [])
    logs.append(
        {
            "agent_name": agent_name,
            "status": status,
            "duration_ms": int((time.perf_counter() - t0) * 1000),
            "error_message": error_message,
            "output_summary": output_summary or {},
        }
    )
    return logs


def build_report_workflow(db: Session):
    """Compile the 12-node stateful LangGraph workflow bound to the active DB session."""

    # Node 1: Request validation
    def node_request_validation(state: WorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        report_type = str(state.get("report_type", "comprehensive")).lower()
        if report_type not in {"personal", "government", "comprehensive"}:
            raise ValueError(f"Unsupported report_type '{report_type}'.")
        city = db.get(City, int(state["city_id"]))
        if not city:
            raise ValueError(f"City {state['city_id']} not found.")
        horizon = min(max(int(state.get("forecast_horizon_days", 10)), 1), 10)
        pollutant = canonical_pollutant(str(state.get("pollutant", "NO2")))

        # Strictly DO NOT load personal health preferences for government reports
        health_profile = None
        if report_type != "government" and state.get("include_personal_preferences", True):
            health_profile = _load_user_health_profile(db, state.get("user_id"))

        return {
            "report_type": report_type,
            "pollutant": pollutant,
            "forecast_horizon_days": horizon,
            "city_name": city.name,
            "city_state": city.state,
            "health_profile": health_profile,
            "logs": _record_log(
                state,
                agent_name="request_validation",
                status="completed",
                t0=t0,
                output_summary={"city": city.name, "report_type": report_type, "horizon_days": horizon},
            ),
        }

    # Node 2: Environmental data retrieval check
    def node_env_data_retrieval(state: WorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        city = db.get(City, int(state["city_id"]))
        return {
            "env_ready": city is not None,
            "logs": _record_log(state, agent_name="environmental_data_retrieval", status="completed", t0=t0),
        }

    # Node 3: Forecast retrieval check
    def node_forecast_retrieval(state: WorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        return {
            "forecast_ready": True,
            "logs": _record_log(state, agent_name="forecast_retrieval", status="completed", t0=t0),
        }

    # Node 4: Agent 1 — Environmental Analysis Agent
    def node_environmental_analysis(state: WorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        try:
            out = run_environmental_analysis_agent(db, city_id=int(state["city_id"]), pollutant=state["pollutant"])
            return {
                "env_analysis": out.model_dump(),
                "logs": _record_log(
                    state,
                    agent_name="environmental_analysis_agent",
                    status="completed",
                    t0=t0,
                    output_summary={"stations": out.station_count, "hotspots": out.hotspot_count},
                ),
            }
        except Exception as exc:
            return {
                "env_analysis": None,
                "errors": list(state.get("errors") or []) + [f"environmental_analysis_agent: {exc}"],
                "logs": _record_log(state, agent_name="environmental_analysis_agent", status="failed", t0=t0, error_message=str(exc)),
            }

    # Node 5: Agent 2 — Forecast Intelligence Agent
    def node_forecast_intelligence(state: WorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        try:
            out = run_forecast_intelligence_agent(
                db,
                city_id=int(state["city_id"]),
                pollutant=state["pollutant"],
                horizon_days=int(state.get("forecast_horizon_days", 10)),
            )
            return {
                "forecast_intel": out.model_dump(),
                "logs": _record_log(
                    state,
                    agent_name="forecast_intelligence_agent",
                    status="completed",
                    t0=t0,
                    output_summary={"status": out.status, "days": len(out.daily_forecasts)},
                ),
            }
        except Exception as exc:
            return {
                "forecast_intel": None,
                "errors": list(state.get("errors") or []) + [f"forecast_intelligence_agent: {exc}"],
                "logs": _record_log(state, agent_name="forecast_intelligence_agent", status="failed", t0=t0, error_message=str(exc)),
            }

    # Node 6: Agent 3 — RAG Research Agent (runs BEFORE Health & Government agents!)
    def node_rag_research(state: WorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        try:
            city = db.get(City, int(state["city_id"]))
            out = run_rag_research_agent(
                db,
                city=city,  # type: ignore[arg-type]
                pollutant=state["pollutant"],
                report_type=state["report_type"],
            )
            return {
                "rag_research": out.model_dump(),
                "logs": _record_log(
                    state,
                    agent_name="rag_research_agent",
                    status="completed",
                    t0=t0,
                    output_summary={"citations": len(out.evidence_items), "jurisdiction": out.jurisdiction_applied},
                ),
            }
        except Exception as exc:
            return {
                "rag_research": RAGResearchOutput(jurisdiction_applied="Global", limitations=[str(exc)]).model_dump(),
                "errors": list(state.get("errors") or []) + [f"rag_research_agent: {exc}"],
                "logs": _record_log(state, agent_name="rag_research_agent", status="failed", t0=t0, error_message=str(exc)),
            }

    # Node 7: Agent 4 — Personalized Health Advisory Agent
    def node_health_advisory(state: WorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        if state["report_type"] == "government":
            return {
                "health_output": None,
                "logs": _record_log(state, agent_name="personalized_health_advisory_agent", status="skipped", t0=t0),
            }
        try:
            env_obj = EnvironmentalAnalysisOutput(**(state["env_analysis"] or {}))
            fcst_obj = ForecastIntelligenceOutput(**(state["forecast_intel"] or {}))
            rag_obj = RAGResearchOutput(**(state["rag_research"] or {}))
            out = run_personalized_health_agent(
                env_analysis=env_obj,
                forecast_intel=fcst_obj,
                rag_research=rag_obj,
                health_profile=state.get("health_profile"),
            )
            return {
                "health_output": out.model_dump(),
                "logs": _record_log(
                    state,
                    agent_name="personalized_health_advisory_agent",
                    status="completed",
                    t0=t0,
                    output_summary={"days": len(out.daily_precautions), "llm_status": out.llm_status},
                ),
            }
        except Exception as exc:
            return {
                "health_output": None,
                "errors": list(state.get("errors") or []) + [f"personalized_health_advisory_agent: {exc}"],
                "logs": _record_log(state, agent_name="personalized_health_advisory_agent", status="failed", t0=t0, error_message=str(exc)),
            }

    # Node 8: Agent 5 — Government Policy Agent
    def node_government_policy(state: WorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        if state["report_type"] == "personal":
            return {
                "gov_output": None,
                "logs": _record_log(state, agent_name="government_policy_agent", status="skipped", t0=t0),
            }
        try:
            city = db.get(City, int(state["city_id"]))
            env_obj = EnvironmentalAnalysisOutput(**(state["env_analysis"] or {}))
            fcst_obj = ForecastIntelligenceOutput(**(state["forecast_intel"] or {}))
            rag_obj = RAGResearchOutput(**(state["rag_research"] or {}))
            out = run_government_policy_agent(
                city=city,  # type: ignore[arg-type]
                env_analysis=env_obj,
                forecast_intel=fcst_obj,
                rag_research=rag_obj,
            )
            return {
                "gov_output": out.model_dump(),
                "logs": _record_log(
                    state,
                    agent_name="government_policy_agent",
                    status="completed",
                    t0=t0,
                    output_summary={"recommendations": len(out.recommendations), "grap": out.jurisdiction_grap_applicable},
                ),
            }
        except Exception as exc:
            return {
                "gov_output": None,
                "errors": list(state.get("errors") or []) + [f"government_policy_agent: {exc}"],
                "logs": _record_log(state, agent_name="government_policy_agent", status="failed", t0=t0, error_message=str(exc)),
            }

    # Node 9: Agent 6 — Master Report Agent
    def node_master_report(state: WorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        city = db.get(City, int(state["city_id"]))
        env_obj = EnvironmentalAnalysisOutput(**(state["env_analysis"] or {}))
        fcst_obj = ForecastIntelligenceOutput(**(state["forecast_intel"] or {}))
        rag_obj = RAGResearchOutput(**(state["rag_research"] or {}))
        health_obj = PersonalizedHealthOutput(**state["health_output"]) if state.get("health_output") else None
        gov_obj = GovernmentPolicyOutput(**state["gov_output"]) if state.get("gov_output") else None

        master = run_master_report_agent(
            db,
            city=city,  # type: ignore[arg-type]
            report_type=state["report_type"],
            pollutant=state["pollutant"],
            env_analysis=env_obj,
            forecast_intel=fcst_obj,
            rag_research=rag_obj,
            health_output=health_obj,
            gov_output=gov_obj,
            included_sections=state.get("included_sections"),
        )
        return {
            "master_report": master.model_dump(),
            "logs": _record_log(
                state,
                agent_name="master_report_agent",
                status="completed",
                t0=t0,
                output_summary={"sections": len(master.sections), "citations": len(master.citations)},
            ),
        }

    # Node 10: Citation and numerical consistency validation
    def node_citation_consistency(state: WorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        master = MasterReportOutput(**(state["master_report"] or {}))
        fcst = ForecastIntelligenceOutput(**(state["forecast_intel"] or {}))
        section_d = next((s for s in master.sections if s.section_code == "D"), None)

        numerical_match = True
        if section_d and section_d.structured_data and fcst.daily_forecasts:
            stored_days = section_d.structured_data.get("daily_forecasts") or []
            if len(stored_days) != len(fcst.daily_forecasts):
                numerical_match = False
            else:
                for a, b in zip(stored_days, fcst.daily_forecasts):
                    if a.get("predicted_concentration") != b.get("predicted_concentration"):
                        numerical_match = False
                        break

        gov_privacy_ok = (master.report_type != "government") or all(s.section_code != "F" for s in master.sections)
        citation_ok = len(master.citations) > 0
        validation = {
            "numerical_consistency_passed": numerical_match,
            "government_privacy_passed": gov_privacy_ok,
            "citations_attached": citation_ok,
            "citation_count": len(master.citations),
            "unavailable_sections": master.unavailable_sections,
        }
        return {
            "validation_report": validation,
            "logs": _record_log(
                state,
                agent_name="citation_consistency_validation",
                status="completed",
                t0=t0,
                output_summary=validation,
            ),
        }

    # Node 11: Report persistence
    def node_report_persistence(state: WorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        master = MasterReportOutput(**(state["master_report"] or {}))
        fcst = ForecastIntelligenceOutput(**(state["forecast_intel"] or {}))
        total_ms = int((time.perf_counter() - float(state.get("started_at_perf", t0))) * 1000)

        report = AIReport(
            user_id=state.get("user_id"),
            city_id=int(state["city_id"]),
            report_type=master.report_type,
            pollutant=master.pollutant,
            observation_date=state.get("observation_date"),
            forecast_horizon_days=int(state.get("forecast_horizon_days", 10)),
            status="completed",
            title=master.title,
            model_version=fcst.model_version,
            forecast_issue_timestamp=fcst.issued_at,
            llm_status=master.llm_status,
            generation_latency_ms=total_ms,
            report_metadata={
                "workflow_run_id": state["workflow_run_id"],
                "validation": state.get("validation_report") or {},
                "errors": state.get("errors") or [],
            },
            completed_at=datetime.now(timezone.utc),
        )
        db.add(report)
        db.flush()

        for sec in master.sections:
            db.add(
                AIReportSection(
                    report_id=report.id,
                    section_code=sec.section_code,
                    title=sec.title,
                    content_markdown=sec.content_markdown,
                    structured_data=sec.structured_data,
                    status=sec.status,
                    agent_name=sec.agent_name,
                )
            )

        for idx, cite in enumerate(master.citations, start=1):
            db.add(
                AIReportCitation(
                    report_id=report.id,
                    citation_number=cite.citation_number or idx,
                    document_id=cite.document_id,
                    document_title=cite.document_title,
                    organization=cite.organization,
                    publication_date=cite.publication_date,
                    source_url=cite.source_url,
                    page_number=cite.page_number,
                    section_heading=cite.section_heading,
                    snippet=cite.snippet,
                )
            )

        all_logs = _record_log(
            state,
            agent_name="report_persistence",
            status="completed",
            t0=t0,
            output_summary={"report_id": report.id},
        )
        for lg in all_logs:
            db.add(
                AgentExecutionLog(
                    report_id=report.id,
                    workflow_run_id=state["workflow_run_id"],
                    agent_name=lg["agent_name"],
                    status=lg["status"],
                    duration_ms=lg["duration_ms"],
                    error_message=lg.get("error_message"),
                    output_summary=lg.get("output_summary"),
                )
            )

        db.commit()
        db.refresh(report)
        return {"report_id": report.id, "logs": all_logs}

    # Node 12: PDF generation
    def node_pdf_generation(state: WorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        report_id = state.get("report_id")
        if not report_id:
            return {"pdf_path": None}
        report = db.get(AIReport, int(report_id))
        if not report:
            return {"pdf_path": None}
        try:
            pdf_path = generate_ai_report_pdf(db, report)
            report.file_uri = str(pdf_path)
            db.add(
                AgentExecutionLog(
                    report_id=report.id,
                    workflow_run_id=state["workflow_run_id"],
                    agent_name="pdf_generation",
                    status="completed",
                    duration_ms=int((time.perf_counter() - t0) * 1000),
                    output_summary={"pdf_file": pdf_path.name},
                )
            )
            db.commit()
            return {"pdf_path": str(pdf_path)}
        except Exception as exc:
            db.add(
                AgentExecutionLog(
                    report_id=report.id,
                    workflow_run_id=state["workflow_run_id"],
                    agent_name="pdf_generation",
                    status="failed",
                    duration_ms=int((time.perf_counter() - t0) * 1000),
                    error_message=str(exc),
                )
            )
            db.commit()
            return {"pdf_path": None, "errors": list(state.get("errors") or []) + [f"pdf_generation: {exc}"]}

    # Conditional routing after RAG Research Agent
    def route_after_rag(state: WorkflowState) -> str:
        rt = state.get("report_type", "comprehensive")
        if rt == "personal":
            return "health_advisory_agent"
        if rt == "government":
            return "government_policy_agent"
        return "health_advisory_agent"

    def route_after_health(state: WorkflowState) -> str:
        if state.get("report_type") == "comprehensive":
            return "government_policy_agent"
        return "master_report_agent"

    graph = StateGraph(WorkflowState)
    graph.add_node("request_validation", node_request_validation)
    graph.add_node("environmental_data_retrieval", node_env_data_retrieval)
    graph.add_node("forecast_retrieval", node_forecast_retrieval)
    graph.add_node("environmental_analysis_agent", node_environmental_analysis)
    graph.add_node("forecast_intelligence_agent", node_forecast_intelligence)
    graph.add_node("rag_research_agent", node_rag_research)
    graph.add_node("health_advisory_agent", node_health_advisory)
    graph.add_node("government_policy_agent", node_government_policy)
    graph.add_node("master_report_agent", node_master_report)
    graph.add_node("citation_consistency_validation", node_citation_consistency)
    graph.add_node("report_persistence", node_report_persistence)
    graph.add_node("pdf_generation", node_pdf_generation)

    graph.add_edge(START, "request_validation")
    graph.add_edge("request_validation", "environmental_data_retrieval")
    graph.add_edge("environmental_data_retrieval", "forecast_retrieval")
    graph.add_edge("forecast_retrieval", "environmental_analysis_agent")
    graph.add_edge("environmental_analysis_agent", "forecast_intelligence_agent")
    graph.add_edge("forecast_intelligence_agent", "rag_research_agent")

    graph.add_conditional_edges(
        "rag_research_agent",
        route_after_rag,
        {
            "health_advisory_agent": "health_advisory_agent",
            "government_policy_agent": "government_policy_agent",
        },
    )
    graph.add_conditional_edges(
        "health_advisory_agent",
        route_after_health,
        {
            "government_policy_agent": "government_policy_agent",
            "master_report_agent": "master_report_agent",
        },
    )
    graph.add_edge("government_policy_agent", "master_report_agent")
    graph.add_edge("master_report_agent", "citation_consistency_validation")
    graph.add_edge("citation_consistency_validation", "report_persistence")
    graph.add_edge("report_persistence", "pdf_generation")
    graph.add_edge("pdf_generation", END)

    return graph.compile()


def execute_multi_agent_report(
    db: Session,
    *,
    city_id: int,
    report_type: str = "comprehensive",
    pollutant: str = "NO2",
    user_id: int | None = None,
    observation_date: str | None = None,
    forecast_horizon_days: int = 10,
    included_sections: list[str] | None = None,
    include_personal_preferences: bool = True,
) -> AIReport:
    """Invoke the compiled 12-node LangGraph multi-agent workflow and return the persisted AIReport."""
    compiled = build_report_workflow(db)
    initial_state: WorkflowState = {
        "workflow_run_id": str(uuid.uuid4()),
        "city_id": city_id,
        "user_id": user_id,
        "report_type": report_type,
        "pollutant": pollutant,
        "observation_date": observation_date,
        "forecast_horizon_days": forecast_horizon_days,
        "included_sections": included_sections,
        "include_personal_preferences": include_personal_preferences,
        "started_at_perf": time.perf_counter(),
        "logs": [],
        "errors": [],
    }
    final_state = compiled.invoke(initial_state)
    report_id = final_state.get("report_id")
    if not report_id:
        raise RuntimeError("Multi-agent report workflow finished without persisting a report.")
    report = db.get(AIReport, int(report_id))
    if not report:
        raise RuntimeError(f"Persisted report {report_id} could not be reloaded.")
    return report
