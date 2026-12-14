# GeoSense AI — Updated Database Schema (31 Tables)

GeoSense AI extends its original 15 spatial tables (Migration `0001_initial_schema`) with 16 non-destructive upgrade tables (Migration `0002_agentic_rag_forecast_upgrade`), fully compatible with PostgreSQL 16 + PostGIS 3.4 in production and SQLite in local development.

## Updated Entity-Relationship Diagram

```mermaid
erDiagram
    users ||--o{ alerts : owns
    users ||--o{ reports : generates
    users ||--o| user_health_preferences : configures
    users ||--o| notification_preferences : configures
    users ||--o{ environmental_alerts : receives
    users ||--o{ ai_reports : requests
    users ||--o{ copilot_conversations : owns
    users ||--o{ knowledge_documents : uploads

    cities ||--o{ stations : contains
    cities ||--o{ satellite_assets : covers
    cities ||--o{ weather_observations : records
    cities ||--o{ weather_forecasts : forecasts
    cities ||--o{ predictions : produces
    cities ||--o{ hotspots : detects
    cities ||--o{ forecast_runs : schedules
    cities ||--o{ ai_reports : summarizes
    cities ||--o{ mitigation_action_plans : targets
    cities ||--o{ policy_recommendations : tracks

    stations ||--o{ observations : measures
    ml_models ||--o{ predictions : generates
    predictions ||--o{ hotspots : clusters

    forecast_runs ||--o{ forecast_values : contains
    forecast_runs ||--o{ forecast_model_metrics : evaluates

    knowledge_documents ||--o{ knowledge_document_versions : tracks
    knowledge_documents ||--o{ ai_report_citations : cited_in

    ai_reports ||--o{ ai_report_sections : includes
    ai_reports ||--o{ ai_report_citations : references
    ai_reports ||--o{ agent_execution_logs : traces

    mitigation_action_plans ||--o{ policy_recommendations : organizes
    copilot_conversations ||--o{ copilot_messages : logs
    alerts ||--o{ alert_events : triggers
```

## Migration `0002_agentic_rag_forecast_upgrade` Tables

| Table | Purpose | Key Indexes & Safeguards |
| :--- | :--- | :--- |
| `user_health_preferences` | Optional personal exposure & activity preferences | Unique `user_id`; Fernet-encrypted `encrypted_sensitivity_payload`; explicit `llm_personalization_consent` flag |
| `forecast_runs` | 10-day forecast run metadata, model version & CPCB AQI sufficiency state | Composite index `(city_id, pollutant, issued_at)` |
| `forecast_values` | Daily horizon predictions (Days 1–10), 80% conformal bounds, AQI, sub-index, weather | Composite index `(city_id, forecast_valid_date)` |
| `forecast_model_metrics` | Rolling-origin backtesting metrics (MAE, RMSE, R², MBE, coverage) across models & horizons | Indexed by `city_id`, `pollutant`, `model_version`, `horizon_days` |
| `knowledge_documents` | Metadata registry synced with ChromaDB vector index | Unique SHA-256 `content_hash`, indexed by `category`, `jurisdiction` |
| `knowledge_document_versions` | Incremental re-indexing history, embedding model & chunk config | FK `document_id` cascade delete |
| `ai_reports` | Multi-agent report header, model version, issue timestamp, latency & PDF URI | Indexed by `city_id`, `report_type`, `created_at` |
| `ai_report_sections` | Structured Sections A–L with immutable numerical `structured_data` JSON | Unique `(report_id, section_code)` |
| `ai_report_citations` | Numbered traceable evidence citations `[1..N]` | FK `report_id`, nullable FK `document_id` |
| `agent_execution_logs` | Per-node LangGraph execution trace, duration (ms), status & errors | Indexed by `workflow_run_id`, `agent_name` |
| `mitigation_action_plans` | Municipal mitigation plans linked to cities & forecast runs | Indexed by `city_id`, `status` |
| `policy_recommendations` | 10-category × 4-horizon mitigation actions with verified implementation status | Indexed by `city_id`, `horizon_tier`, `category`, `status` |
| `notification_preferences` | Per-user AQI/pollutant/shift/freshness alert switches & cooldown hours | Unique `user_id` |
| `environmental_alerts` | Forecast & freshness notifications with issue time, uncertainty note & dedup key | Indexed by `dedup_key`, `triggered_at` |
| `copilot_conversations` | Persisted user Copilot sessions | Indexed by `user_id`, `updated_at` |
| `copilot_messages` | Copilot turns with `route_type`, `citations` JSON, `tools_used` | Indexed by `conversation_id`, `created_at` |
