"""Strict Pydantic v2 schemas for all six GeoSense AI multi-agent inputs and outputs."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class AgentCitation(BaseModel):
    citation_number: int | None = None
    document_id: int | None = None
    document_title: str
    organization: str
    publication_date: str | None = None
    source_url: str | None = None
    page_number: str | None = None
    section_heading: str | None = None
    jurisdiction: str | None = None
    category: str | None = None
    snippet: str | None = None


class EnvironmentalAnalysisOutput(BaseModel):
    city_id: int
    city_name: str
    state: str
    pollutant: str
    data_status: str
    is_demonstration_data: bool
    latest_observed_at: str | None = None
    data_freshness_warning: str | None = None
    current_aqi: dict[str, Any] = Field(default_factory=dict)
    dominant_pollutant: str | None = None
    observed_pollutant_means: dict[str, float] = Field(default_factory=dict)
    estimated_downscaled_mean_ug_m3: float | None = None
    latest_satellite_column_mol_m2: float | None = None
    station_count: int = 0
    hotspot_count: int = 0
    hotspots_summary: list[dict[str, Any]] = Field(default_factory=list)
    weather_summary: dict[str, Any] = Field(default_factory=dict)
    missing_data_notes: list[str] = Field(default_factory=list)
    narrative_summary: str
    measured_vs_estimated_notice: str


class ForecastIntelligenceOutput(BaseModel):
    city_id: int
    city_name: str
    pollutant: str
    status: str
    run_id: int | None = None
    issued_at: str | None = None
    model_version: str | None = None
    model_type: str | None = None
    aqi_supported: bool = False
    aqi_unavailable_reason: str | None = None
    daily_forecasts: list[dict[str, Any]] = Field(default_factory=list)
    high_risk_periods: list[dict[str, Any]] = Field(default_factory=list)
    highest_pollution_day: dict[str, Any] | None = None
    lowest_pollution_day: dict[str, Any] | None = None
    trend_direction: str = "unavailable"
    trend_delta_pct: float = 0.0
    validation_metrics: dict[str, Any] | None = None
    uncertainty_explanation: str
    narrative_summary: str


class RAGResearchOutput(BaseModel):
    query_topics: list[str] = Field(default_factory=list)
    jurisdiction_applied: str
    evidence_items: list[AgentCitation] = Field(default_factory=list)
    health_evidence: list[AgentCitation] = Field(default_factory=list)
    policy_evidence: list[AgentCitation] = Field(default_factory=list)
    scientific_evidence: list[AgentCitation] = Field(default_factory=list)
    evidence_sufficient: bool = False
    limitations: list[str] = Field(default_factory=list)


class DailyHealthPrecaution(BaseModel):
    valid_date: str
    horizon_days: int
    aqi: float | None = None
    aqi_category: str | None = None
    predicted_concentration: float | None = None
    pollutant: str
    exposure_level: str
    precautions: list[str] = Field(default_factory=list)
    activity_guidance: list[dict[str, str]] = Field(default_factory=list)


class PersonalizedHealthOutput(BaseModel):
    city_id: int
    city_name: str
    personalized: bool = False
    llm_status: str = "not_configured"
    medical_disclaimer: str
    urgent_care_notice: str
    daily_precautions: list[DailyHealthPrecaution] = Field(default_factory=list)
    indoor_air_guidance: list[str] = Field(default_factory=list)
    mask_guidance: list[str] = Field(default_factory=list)
    personal_exposure_tips: list[str] = Field(default_factory=list)
    emission_reduction_actions: list[str] = Field(default_factory=list)
    ai_synthesis: str | None = None
    citations: list[AgentCitation] = Field(default_factory=list)


class PolicyRecommendationSchema(BaseModel):
    category: str
    horizon_tier: Literal["immediate", "short_term", "medium_term", "long_term"]
    recommended_action: str
    problem_addressed: str
    supporting_evidence: str
    responsible_authority: str
    priority_level: Literal["critical", "high", "medium", "low"]
    timeframe: str
    performance_indicator: str
    citations: list[dict[str, Any]] = Field(default_factory=list)
    limitations: str


class GovernmentPolicyOutput(BaseModel):
    city_id: int
    city_name: str
    state: str
    jurisdiction_grap_applicable: bool
    llm_status: str = "not_configured"
    legal_disclaimer: str
    priority_hotspots: list[dict[str, Any]] = Field(default_factory=list)
    monitoring_coverage_gaps: list[dict[str, str]] = Field(default_factory=list)
    recommendations: list[PolicyRecommendationSchema] = Field(default_factory=list)
    ai_synthesis: str | None = None
    citations: list[AgentCitation] = Field(default_factory=list)


class ReportSectionSchema(BaseModel):
    section_code: str
    title: str
    content_markdown: str
    structured_data: dict[str, Any] | None = None
    status: Literal["completed", "unavailable", "regenerated"] = "completed"
    agent_name: str


class MasterReportOutput(BaseModel):
    title: str
    report_type: Literal["personal", "government", "comprehensive"]
    city_id: int
    city_name: str
    pollutant: str
    llm_status: str
    sections: list[ReportSectionSchema] = Field(default_factory=list)
    citations: list[AgentCitation] = Field(default_factory=list)
    consistency_checks: dict[str, Any] = Field(default_factory=dict)
    unavailable_sections: list[str] = Field(default_factory=list)
