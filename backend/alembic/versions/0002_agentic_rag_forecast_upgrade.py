"""Add 16 tables for 10-day AQI forecasting, RAG knowledge base, multi-agent AI reports,
personal health preferences, government action plans, extended alerts, and copilot conversations.

Revision ID: 0002_agentic_rag_forecast_upgrade
Revises: 0001_initial_schema
Create Date: 2026-12-14 00:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core.database import Base
import app.models  # noqa: F401

revision: str = "0002_agentic_rag_forecast_upgrade"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_TABLES = [
    "user_health_preferences",
    "forecast_runs",
    "forecast_values",
    "forecast_model_metrics",
    "knowledge_documents",
    "knowledge_document_versions",
    "ai_reports",
    "ai_report_sections",
    "ai_report_citations",
    "agent_execution_logs",
    "mitigation_action_plans",
    "policy_recommendations",
    "notification_preferences",
    "environmental_alerts",
    "copilot_conversations",
    "copilot_messages",
]


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())
    tables_to_create = [
        Base.metadata.tables[name]
        for name in NEW_TABLES
        if name in Base.metadata.tables and name not in existing
    ]
    if tables_to_create:
        Base.metadata.create_all(bind=bind, tables=tables_to_create)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())
    for name in reversed(NEW_TABLES):
        if name in existing:
            op.drop_table(name)
