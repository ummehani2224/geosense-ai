# GeoSense AI — Advanced Agentic AI, RAG, 10-Day AQI Forecasting & Decision Support Upgrade Plan

## Existing Codebase Audit Summary

### Implemented & Preserved
- **Backend (`backend/app`)**: FastAPI modular monolith with 15 SQLAlchemy tables (PostGIS + SQLite dual-dialect), JWT + Argon2 + CSRF + RBAC auth, Redis + memory fallback cache, CPCB CSV importer, Open-Meteo historical/forecast adapter, GEE/OpenAQ/CDS/OSM adapters, 500 m / gated 100 m spatial downscaling, 24h/48h/72h LightGBM forecaster, UTM DBSCAN hotspots, basic ReportLab/CSV/GeoJSON/GeoTIFF reports, basic alerts, basic Groq copilot.
- **Frontend (`frontend/src`)**: React 18 + TypeScript + Vite + Tailwind CSS + MapLibre GL JS + Recharts + TanStack Query + Zustand with 11 pages and deep forest green / slate neutral SaaS design tokens.

### Pre-Existing Defects Identified During Audit
1. `backend/app/integrations/cpcb_importer.py`: In-batch duplicate rows within a single CSV upload trigger SQLite `IntegrityError` prior to DB flush.
2. `frontend/src/vite-env.d.ts`: Missing Vite client type reference causing `TS2339` on `import.meta.env`.
3. `frontend/tests/setup.ts`: Missing `URL.createObjectURL` polyfill required by `maplibre-gl` in `jsdom`.

### Gaps Addressed by This Upgrade
1. **10-Day Multi-Horizon Forecasting & CPCB Indian AQI Engine**: Extend beyond 24h/48h/72h NO₂-only forecasting to validated 1–10 day direct multi-horizon forecasting (Persistence, Random Forest, XGBoost, LightGBM, optional LSTM), rolling-origin backtesting, conformal/quantile uncertainty bands, and official CPCB NAQI breakpoint + data-sufficiency calculation (minimum 3 pollutants including PM2.5 or PM10).
2. **Forecast Intelligence Dashboard**: Dedicated 10-day forecast page with interactive uncertainty band charts, 10 clickable daily cards, pollutant breakdown, horizon/pollutant filters, model comparison metrics, and on-demand training workflow.
3. **Complete RAG Knowledge Base**: LangChain text splitters, ChromaDB persistent vector store, configurable Sentence Transformers embeddings, BM25 hybrid retrieval + RRF, curated public environmental corpus (WHO, CPCB, NAAQS, NCAP, CAQM GRAP, ISRO, ESA Sentinel-5P, NASA, public health, GeoSense docs), SSRF/prompt-injection/upload safeguards, and Knowledge Base Administration dashboard.
4. **LangGraph 6-Agent Multi-Agent Orchestration**: Structured Pydantic schemas, conditional routing by report type (`personal`, `government`, `comprehensive`), parallel analytics, failure isolation, execution logs, and citation/numerical consistency validation.
5. **Personal Health Advisor & Government Environmental Intelligence**: Encrypted optional health preferences (non-PII minimal transfer with consent, strict medical disclaimers), 10-category × 4-horizon government mitigation engine (jurisdiction-gated GRAP, actionable status tracking).
6. **AI Report Studio & Rich ReportLab PDF**: Sections A–L, individual section regeneration without altering numerical predictions, embedded charts, PDF preview/download, CSV forecast export, JSON export, and strict PHI exclusion from government reports.
7. **RAG-Powered GeoSense Copilot**: Query router across environmental DB, 10-day forecasts, health/policy RAG, and geospatial hotspots; persisted conversations; clickable citation drawer; copy & export.
8. **Extended Alerts, Isolated Caching, Full Verification & Documentation**: Forecast/AQI/shift/freshness alerts with deduplication & cooldown, user/version-isolated cache keys, ML/RAG/Agent/Backend/Frontend tests, actual RAG & report evaluation benchmark, and updated documentation with Mermaid diagrams.

## Phased Execution Schedule
- **Phase 1**: Audit, baseline test verification, fix pre-existing baseline bugs, install dependencies.
- **Phase 2**: Database models + Alembic migration `0002`, CPCB AQI engine (`app/ml/aqi.py`), 10-day direct multi-horizon forecaster (`app/ml/forecast_10day.py`), Open-Meteo 10-day support, multi-pollutant demo fixtures, `/api/v1/forecasts/*` endpoints.
- **Phase 3**: Upgraded Forecast Intelligence frontend page.
- **Phase 4**: Curated verified public reference documents, RAG ingestion & ChromaDB + BM25 hybrid retriever (`app/rag/*`), `/api/v1/knowledge/*` endpoints.
- **Phase 5–7**: LangGraph 12-node 6-agent workflow (`app/agents/*`), encrypted Health Preferences & Advisory APIs (`/api/v1/health/*`), Government Analysis & Action Plan APIs (`/api/v1/government/*`), Personal Health Advisor & Government Intelligence frontend pages.
- **Phase 8**: AI Report Studio APIs (`/api/v1/ai-reports/*`), multi-page ReportLab PDF generator with embedded charts, AI Report Studio frontend page.
- **Phase 9**: RAG-powered GeoSense Copilot (`/api/v1/copilot/*`) and upgraded Copilot UI with conversation history & citation drawer.
- **Phase 10**: Extended alerts, isolated caching, Knowledge Base Admin UI, Satellite Monitoring page, updated 13-item sidebar, full backend/frontend test suites, RAG & report evaluation script, updated README & architecture/RAG/agent/ER docs.
