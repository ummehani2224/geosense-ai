"""AI Report Studio API endpoints backed by the 12-node LangGraph multi-agent workflow."""

from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.llm import call_groq_chat
from app.agents.workflow import execute_multi_agent_report
from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.storage import safe_resolve_path
from app.models import (
    AIReport,
    AIReportCitation,
    AIReportSection,
    AgentExecutionLog,
    City,
    User,
    UserRole,
)
from app.services.ai_report_pdf import generate_ai_report_pdf

router = APIRouter(prefix="/ai-reports", tags=["AI Report Studio"])


class GenerateAIReportRequest(BaseModel):
    city_id: int
    report_type: Literal["personal", "government", "comprehensive"] = "comprehensive"
    pollutant: str = Field(default="NO2")
    observation_date: str | None = None
    forecast_horizon_days: int = Field(default=10, ge=1, le=10)
    included_sections: list[str] | None = None
    include_personal_preferences: bool = True


class RegenerateSectionRequest(BaseModel):
    section_code: str = Field(..., min_length=1, max_length=2)


def _serialize_report_summary(report: AIReport, city_name: str) -> dict[str, Any]:
    settings = get_settings()
    return {
        "id": report.id,
        "city_id": report.city_id,
        "city_name": city_name,
        "report_type": report.report_type,
        "pollutant": report.pollutant,
        "observation_date": report.observation_date,
        "forecast_horizon_days": report.forecast_horizon_days,
        "status": report.status,
        "title": report.title,
        "model_version": report.model_version,
        "forecast_issue_timestamp": report.forecast_issue_timestamp,
        "llm_status": report.llm_status,
        "generation_latency_ms": report.generation_latency_ms,
        "created_at": report.created_at.isoformat(),
        "completed_at": report.completed_at.isoformat() if report.completed_at else None,
        "pdf_url": f"{settings.API_PREFIX}/ai-reports/{report.id}/pdf" if report.file_uri else None,
    }


def _serialize_report_detail(db: Session, report: AIReport) -> dict[str, Any]:
    city = db.get(City, report.city_id)
    summary = _serialize_report_summary(report, city.name if city else f"City {report.city_id}")
    sections = list(
        db.scalars(
            select(AIReportSection)
            .where(AIReportSection.report_id == report.id)
            .order_by(AIReportSection.section_code.asc())
        ).all()
    )
    citations = list(
        db.scalars(
            select(AIReportCitation)
            .where(AIReportCitation.report_id == report.id)
            .order_by(AIReportCitation.citation_number.asc())
        ).all()
    )
    logs = list(
        db.scalars(
            select(AgentExecutionLog)
            .where(AgentExecutionLog.report_id == report.id)
            .order_by(AgentExecutionLog.id.asc())
        ).all()
    )
    return {
        **summary,
        "sections": [
            {
                "id": s.id,
                "section_code": s.section_code,
                "title": s.title,
                "content_markdown": s.content_markdown,
                "structured_data": s.structured_data,
                "status": s.status,
                "agent_name": s.agent_name,
                "updated_at": s.updated_at.isoformat() if s.updated_at else None,
            }
            for s in sections
        ],
        "citations": [
            {
                "id": c.id,
                "citation_number": c.citation_number,
                "document_id": c.document_id,
                "document_title": c.document_title,
                "organization": c.organization,
                "publication_date": c.publication_date,
                "source_url": c.source_url,
                "page_number": c.page_number,
                "section_heading": c.section_heading,
                "snippet": c.snippet,
            }
            for c in citations
        ],
        "agent_logs": [
            {
                "agent_name": lg.agent_name,
                "status": lg.status,
                "duration_ms": lg.duration_ms,
                "error_message": lg.error_message,
                "executed_at": lg.executed_at.isoformat(),
            }
            for lg in logs
        ],
        "report_metadata": report.report_metadata,
    }


def _authorize_report_access(report: AIReport, current_user: User) -> None:
    if report.report_type == "personal" and report.user_id != current_user.id and current_user.role != UserRole.ADMIN.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot access another user's personal health report.")


@router.post("/generate", status_code=status.HTTP_201_CREATED)
def generate_report(
    payload: GenerateAIReportRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    city = db.get(City, payload.city_id)
    if not city:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="City not found.")

    report = execute_multi_agent_report(
        db,
        city_id=payload.city_id,
        report_type=payload.report_type,
        pollutant=payload.pollutant,
        user_id=current_user.id,
        observation_date=payload.observation_date,
        forecast_horizon_days=payload.forecast_horizon_days,
        included_sections=payload.included_sections,
        include_personal_preferences=(
            payload.include_personal_preferences if payload.report_type != "government" else False
        ),
    )
    return _serialize_report_detail(db, report)


@router.get("")
def list_ai_reports(
    city_id: int | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    stmt = (
        select(AIReport, City.name)
        .join(City, City.id == AIReport.city_id)
        .order_by(AIReport.created_at.desc())
        .limit(limit)
    )
    if city_id is not None:
        stmt = stmt.where(AIReport.city_id == city_id)
    if current_user.role != UserRole.ADMIN.value:
        stmt = stmt.where(
            (AIReport.user_id == current_user.id) | (AIReport.report_type == "government")
        )
    rows = db.execute(stmt).all()
    return {"items": [_serialize_report_summary(r, cname) for r, cname in rows]}


@router.get("/{report_id}")
def get_ai_report(
    report_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    report = db.get(AIReport, report_id)
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AI report not found.")
    _authorize_report_access(report, current_user)
    return _serialize_report_detail(db, report)


@router.get("/{report_id}/pdf")
def download_ai_report_pdf(
    report_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FileResponse:
    report = db.get(AIReport, report_id)
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AI report not found.")
    _authorize_report_access(report, current_user)

    if not report.file_uri or not Path(report.file_uri).exists():
        pdf_path = generate_ai_report_pdf(db, report)
        report.file_uri = str(pdf_path)
        db.commit()

    storage_root = get_settings().storage_root
    target = Path(report.file_uri).resolve()
    try:
        rel = str(target.relative_to(storage_root))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid report file path.") from exc
    resolved = safe_resolve_path(storage_root, rel)
    return FileResponse(path=str(resolved), filename=resolved.name, media_type="application/pdf")


@router.get("/{report_id}/csv")
def download_ai_report_forecast_csv(
    report_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    """Export the structured 10-day forecast values from an AI report as CSV."""
    report = db.get(AIReport, report_id)
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AI report not found.")
    _authorize_report_access(report, current_user)

    sec_d = db.scalar(
        select(AIReportSection).where(AIReportSection.report_id == report.id, AIReportSection.section_code == "D")
    )
    days = ((sec_d.structured_data or {}).get("daily_forecasts") or []) if sec_d else []
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["valid_date", "horizon_days", "pollutant", "predicted_concentration", "lower_bound", "upper_bound", "unit", "aqi", "aqi_category"]
    )
    for d in days:
        writer.writerow(
            [
                d.get("valid_date"),
                d.get("horizon_days"),
                d.get("pollutant"),
                d.get("predicted_concentration"),
                d.get("lower_bound"),
                d.get("upper_bound"),
                d.get("unit"),
                d.get("aqi"),
                d.get("aqi_category"),
            ]
        )
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="geosense_report_{report.id}_forecast.csv"'},
    )


@router.get("/{report_id}/citations")
def get_ai_report_citations(
    report_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    report = db.get(AIReport, report_id)
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AI report not found.")
    _authorize_report_access(report, current_user)
    citations = list(
        db.scalars(
            select(AIReportCitation)
            .where(AIReportCitation.report_id == report.id)
            .order_by(AIReportCitation.citation_number.asc())
        ).all()
    )
    return {
        "report_id": report.id,
        "citations": [
            {
                "id": c.id,
                "citation_number": c.citation_number,
                "document_id": c.document_id,
                "document_title": c.document_title,
                "organization": c.organization,
                "publication_date": c.publication_date,
                "source_url": c.source_url,
                "page_number": c.page_number,
                "section_heading": c.section_heading,
                "snippet": c.snippet,
            }
            for c in citations
        ],
    }


@router.post("/{report_id}/regenerate-section")
def regenerate_report_section(
    report_id: int,
    payload: RegenerateSectionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Regenerate narrative prose of a single section WITHOUT altering underlying numerical forecast values."""
    report = db.get(AIReport, report_id)
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AI report not found.")
    _authorize_report_access(report, current_user)

    code = payload.section_code.upper()
    section = db.scalar(
        select(AIReportSection).where(AIReportSection.report_id == report.id, AIReportSection.section_code == code)
    )
    if not section:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Section '{code}' not found in report {report_id}.")

    # Preserve exact numerical structured_data untouched!
    original_structured = section.structured_data
    llm_res = call_groq_chat(
        system_prompt=(
            "Rewrite and clarify the narrative framing of this GeoSense AI report section. "
            "CRITICAL RULE: Do NOT alter, round differently, or invent any numerical measurement, AQI value, "
            "forecast concentration, prediction interval, or model metric. Preserve all [N] citations."
        ),
        user_prompt=f"Section {section.section_code}: {section.title}\n\nExisting content:\n{section.content_markdown}",
        max_tokens=550,
    )
    if llm_res.status == "available" and llm_res.text:
        section.content_markdown = llm_res.text.strip()
        section.status = "regenerated"
    else:
        # Honest fallback: keep verified deterministic content untouched and note LLM status
        if "Refreshed narrative check:" not in section.content_markdown:
            section.content_markdown = (
                section.content_markdown
                + f"\n\n*Refreshed narrative check: LLM synthesis currently `{llm_res.status}`; verified numerical values preserved unchanged.*"
            )
        section.status = "regenerated"

    section.structured_data = original_structured
    db.commit()

    # Re-render PDF with updated narrative
    pdf_path = generate_ai_report_pdf(db, report)
    report.file_uri = str(pdf_path)
    db.commit()
    return _serialize_report_detail(db, report)
