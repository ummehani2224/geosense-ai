# GeoSense AI — Implementation Plan

> **Platform:** GeoSense AI — Satellite-Based Air Quality Downscaling, Pollution Forecasting and Environmental Risk Intelligence Platform  
> **Tagline:** *Intelligence beyond the visible.*  
> **Inspiration:** ISRO Smart India Hackathon 2024 — SIH1734 (*Downscaling of Satellite-Based Air Quality Maps Using AI/ML*)

---

## 1. Architecture Overview

GeoSense AI is structured as a **modular monolith** with a decoupled background worker layer and reproducible ML pipeline:

```mermaid
flowchart TB
    subgraph Client["Frontend (React + TypeScript + Vite)"]
        UI["Editorial SaaS UI\n(Tailwind + Radix + Framer Motion)"]
        Maps["GIS Workspace\n(MapLibre GL JS + Deck.gl)"]
        Charts["Analytics & XAI Charts\n(Recharts)"]
        State["TanStack Query + Zustand"]
    end

    subgraph API["Backend Modular Monolith (FastAPI + Python 3.11+)"]
        Auth["Auth & RBAC\n(JWT + Argon2/Bcrypt + CSRF)"]
        GeoAPI["Geo & Observations API"]
        MLAPI["Downscaling / Forecast / Hotspot / XAI API"]
        TileAPI["COG Raster Tile & Sample API"]
        ReportAPI["Reports, Alerts & Copilot API"]
        AdminAPI["Health, Readiness & System Status API"]
    end

    subgraph Workers["Async Workers (Celery + Redis)"]
        IngestW["Ingestion Worker\n(GEE / OpenAQ / CPCB / Open-Meteo / CDS / OSM)"]
        MLW["Training & Batch Inference Worker"]
        ReportW["PDF / GeoJSON / GeoTIFF Report Worker"]
    end

    subgraph Storage["Persistence & Storage"]
        PG[("PostgreSQL + PostGIS\n(Spatial Tables & GiST Indexes)")]
        Redis[("Redis\n(Cache + Celery Broker/Backend)")]
        FS[("Raster & Artifact Storage\n(Local FS / Optional S3)")]
    end

    Client <-->|"REST /api/v1 + SSE"| API
    API <--> PG
    API <--> Redis
    API <--> FS
    API -->|"Enqueue Jobs"| Redis
    Workers <--> Redis
    Workers <--> PG
    Workers <--> FS
```

### Scientific & Engineering Guardrails
1. **No fabricated measurements or metrics:** Every observation, raster, forecast, and model evaluation metric is traceable to persisted data or actual model evaluation artifacts. Missing data renders an explicit unavailable-data state.
2. **Physical unit integrity:** Satellite tropospheric $\text{NO}_2$ column density ($\text{mol/m}^2$ or $\mu\text{mol/m}^2$) and ground-level surface concentration ($\mu\text{g/m}^3$) are never conflated or converted via a naive scalar factor; surface concentration is estimated via trained multivariate models with separate map legends.
3. **Explicit provenance & demonstration labelling:** Local development works without paid external API keys via a clearly labelled **Demonstration Mode** dataset with documented provenance. Synthetic test fixtures are always explicitly tagged `synthetic`.
4. **Dual database support for frictionless local verification:** Primary production/Docker schema targets **PostgreSQL + PostGIS** via SQLAlchemy 2 + GeoAlchemy2 + Alembic. When local PostgreSQL/Docker is unavailable on a developer workstation, the backend also supports a zero-friction **SQLite + SpatiaLite/WKT fallback** (explicitly reported in `/api/v1/system/configuration-status`) so every endpoint, query, migration, and automated test can run and be verified cleanly while retaining 100% PostGIS fidelity in Docker/production.

---

## 2. Repository Structure

```text
GeoSense-AI/
├── frontend/                  # React + TS + Vite + Tailwind + MapLibre GL JS
├── backend/                   # FastAPI + SQLAlchemy 2 + Alembic + Celery + Pytest
├── ml/                        # Preprocessing, feature engineering, training, evaluation, inference
├── data/                      # raw/, processed/, samples/, manifests/ (no large blobs committed)
├── infrastructure/            # Dockerfiles, Nginx reverse proxy, GitHub Actions CI
├── scripts/                   # DB migrate, sample import, training, dev startup scripts
├── docs/                      # Architecture, API Setup, DB Schema, ML Methodology, Deployment, Evaluation
├── docker-compose.yml         # Local development stack (PostGIS, Redis, Backend, Worker, Beat, Frontend)
├── docker-compose.prod.yml    # Production deployment stack
├── README.md
├── IMPLEMENTATION_PLAN.md
├── IMPLEMENTATION_STATUS.md
├── DATA_SOURCES.md
└── MODEL_CARD.md
```

---

## 3. Phased Milestones & Acceptance Criteria

### Phase 1 — Foundation, Infrastructure & Database
- **Deliverables:**
  - Complete monorepo layout, `.gitignore`, `.env.example` files (backend & frontend).
  - Dockerfiles, `docker-compose.yml`, `docker-compose.prod.yml`, GitHub Actions CI workflow.
  - FastAPI application skeleton with structured logging, config validation (secret-safe), CORS, rate limiting, and standardized error responses.
  - All 15 SQLAlchemy 2 models (`users`, `cities`, `stations`, `observations`, `satellite_assets`, `weather_observations`, `weather_forecasts`, `ml_models`, `predictions`, `hotspots`, `processing_jobs`, `alerts`, `alert_events`, `reports`, `data_sources`) with PostGIS geometry columns, GiST/timestamp indexes, unique constraints, and Alembic initial migration.
  - Health, readiness, data-sources, and configuration-status endpoints.
  - React + TypeScript + Vite + Tailwind CSS frontend scaffold with GeoSense AI design tokens (`#F7F8F5`, `#FFFFFF`, `#142820`, `#176B50`, `#0D9488`, `#66756D`, `#E1E8E3`), typography (`Plus Jakarta Sans` / `Inter`, tabular numerals), light/dark theme support, and accessible UI primitives.
- **Acceptance Criteria:**
  - Backend starts cleanly; `/api/v1/system/health` and `/api/v1/system/configuration-status` pass tests.
  - Database tables initialize and migrate cleanly.
  - Frontend builds (`npm run build`) and type-checks (`tsc --noEmit`) with zero errors.

### Phase 2 — Authentication, Public Landing, Dashboard & Interactive GIS
- **Deliverables:**
  - Auth endpoints (`/auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout`, `/auth/me`) with bcrypt/Argon2 hashing, JWT access/refresh tokens, HttpOnly cookie option + CSRF protection, RBAC (`viewer`, `researcher`, `analyst`, `admin`), and clearly labelled local demo account.
  - Geographical & observation endpoints (`/cities`, `/stations`, `/locations/search`, `/observations`, `/air-quality/summary`, `/air-quality/history`, `/satellite/assets`, `/weather`, `/weather/forecast`).
  - Curated, explicitly documented sample dataset for **Delhi NCR** (primary) and **Bhopal** (secondary) with sample GeoJSON city boundaries, monitoring stations, historical observations, weather records, and sample GeoTIFF assets + reproducible import script (`scripts/import_sample_data.py`).
  - Frontend pages:
    - Page 1: Editorial Public Landing Page (*See pollution beyond the visible.*)
    - Page 2: Authentication (Login / Register / Profile / Demo Account Banner)
    - Page 3: Enterprise Overview Dashboard (collapsible sidebar, city/pollutant/date controls, freshness, KPIs, mini map, trend chart, alerts, data source & model status)
    - Page 4: Full-screen Geospatial Explorer (MapLibre GL JS, layer switcher, opacity slider, clickable inspection panel, legends with units, GeoJSON/GeoTIFF export).
- **Acceptance Criteria:**
  - Auth flow, RBAC, and sample dataset import tests pass.
  - Overview Dashboard and GIS Explorer render live backend data and honest unavailable states.

### Phase 3 — External Data Integrations & Geospatial Preprocessing Pipeline
- **Deliverables:**
  - Independent provider adapters (`backend/app/integrations/`) with timeouts, retries, rate-limit handling, caching, provenance metadata, and graceful missing-credential handling:
    - Google Earth Engine (`COPERNICUS/S5P/OFFL/L3_NO2`, `COPERNICUS/S2_SR_HARMONIZED` NDVI, `USGS/SRTMGL1_003`, ERA5-Land)
    - CPCB validated CSV importer (with upload validation, size limits, unit checks, duplicate prevention)
    - OpenAQ v3 API adapter
    - Open-Meteo historical & forecast weather adapter (strict separation of historical reanalysis vs. operational forecast)
    - Copernicus CDS API optional adapter (ERA5 / ERA5-Land NetCDF/GRIB)
    - OpenStreetMap road density & built-up proxy feature extractor with local caching
  - Reproducible geospatial preprocessing pipeline (`ml/preprocessing/` & `ml/feature_engineering/`): CRS handling (WGS84 API / UTM projected CRS for metric 500m & 100m grids), clipping, reprojection, alignment, temporal matching, QC filtering, dataset manifest & versioning.
- **Acceptance Criteria:**
  - Provider adapter unit tests (mocked HTTP/API responses + missing credential behavior) pass.
  - CPCB CSV import and geospatial grid generation tests pass.

### Phase 4 — Spatial Downscaling ML Pipeline & Raster Visualization
- **Deliverables:**
  - Complete ML training & evaluation pipeline (`ml/training/`, `ml/evaluation/`, `ml/inference/`):
    - Baselines: Climatology/Mean, Satellite-only Regression, IDW Surface Interpolation
    - Tree ensembles: Random Forest, XGBoost, LightGBM
    - Optional PyTorch residual spatial network scaffold
    - Leakage-free `Pipeline` fitted on training splits only; spatially grouped CV (held-out stations) + temporal holdout evaluation; MAE, RMSE, $R^2$, MBE, quantile uncertainty intervals.
    - Strict sample-count validation (refuses training with descriptive error if data is insufficient).
    - Fine-grid (500 m; experimental 100 m gated by validation) batch inference producing GeoTIFF + uncertainty GeoTIFF + metadata JSON.
  - Backend tile/sample serving (`/predictions/{id}/tiles/{z}/{x}/{y}`, `/predictions/{id}/sample`) and background job tracking (`/downscaling/jobs`, `/jobs/{id}`, `/jobs/{id}/events` via SSE/polling).
  - Frontend Page 5: Downscaling Laboratory (synchronized coarse satellite vs. fine-grid estimated maps, interactive swipe comparison slider, separate unit legends, uncertainty overlay, job progress, downloads).
- **Acceptance Criteria:**
  - Training runs cleanly on the validated dataset, generates real evaluation JSON artifacts, produces real GeoTIFF predictions, and serves raster PNG tiles + point samples via API.

### Phase 5 — Forecasting, Hotspot Intelligence, XAI & Research Dashboard
- **Deliverables:**
  - Model B: Multi-horizon 24h / 48h / 72h NO₂ forecasting (Persistence baseline + LightGBM/XGBoost with lag/rolling features and forecast weather; strict anti-leakage).
  - Model C: Spatial hotspot & anomaly detection (metric-projected DBSCAN clustering + Isolation Forest + persistence scoring; no unverified causal attribution).
  - Model D: Explainable AI (SHAP global & local feature contributions + quantile uncertainty calibration).
  - Frontend pages:
    - Page 6: Forecasting Dashboard (24h/48h/72h horizons, intervals, weather context, station selector, evaluation metrics, thresholds)
    - Page 7: Hotspot Intelligence (spatial clusters, persistence ranking, anomalies, risk statistics)
    - Page 8: Research & Model Performance (model registry table, MAE/RMSE/$R^2$/MBE, spatial & temporal validation, actual-vs-predicted scatter, residual distribution, SHAP chart, downloadable model card).
- **Acceptance Criteria:**
  - Forecasting, hotspot, and SHAP endpoints return verified evaluation artifacts; frontend renders honest setup states if models are untrained.

### Phase 6 — Reports, Alerts, GeoSense Copilot & Administration
- **Deliverables:**
  - Reports & Alerts backend (`/alerts`, `/alerts/history`, `/reports`, `/reports/{id}/download` with PDF via ReportLab/WeasyPrint, CSV, GeoJSON, GeoTIFF) including data provenance, model version, uncertainty, and scientific limitations.
  - Optional GeoSense Copilot (`/assistant/chat`) backed by Groq-compatible LLM API with read-only backend data-retrieval tools, citation enforcement, refusal to fabricate values, and graceful disable state when `GROQ_API_KEY` is unset.
  - Administration & Settings endpoints and UI (user/role management, city management, data source health, ingestion/training job history, model registry, cache flush, data freshness).
  - Frontend pages 9, 10, and 11.
- **Acceptance Criteria:**
  - Alerts CRUD, PDF/CSV/GeoJSON report downloads, Copilot missing-key graceful state, and Admin RBAC tests pass.

### Phase 7 — Verification, Security Audit & Complete Documentation
- **Deliverables:**
  - Backend Pytest suite (auth, repos, API validation, adapters, CSV import, geospatial, ML inference, missing credentials, job failures).
  - Frontend Vitest suite (components, API error states, form validation, navigation, map wrapper, empty states) + Playwright E2E spec for critical user journeys.
  - Security & lint checks (CORS, CSRF, path traversal protection, file upload size/type checks, secret redaction).
  - Comprehensive documentation: `README.md`, `DATA_SOURCES.md`, `MODEL_CARD.md`, `docs/ARCHITECTURE.md`, `docs/API_SETUP.md`, `docs/DATABASE_SCHEMA.md`, `docs/ML_METHODOLOGY.md`, `docs/DEPLOYMENT.md`, `docs/RESEARCH_EVALUATION.md`, and final `IMPLEMENTATION_STATUS.md`.

---

## 4. Environment & Dependency Notes

- **Python:** Managed via `uv` / Python 3.11+ virtual environment inside `backend/.venv`.
- **Node.js:** Required for `frontend/` build, type-checking, and Vitest/Playwright tests. Any missing host runtimes (e.g. Node.js, Docker, local PostgreSQL) will be checked and explicitly documented in `IMPLEMENTATION_STATUS.md`.
- **Optional External Credentials:** GEE, OpenAQ, CDS, Groq, AWS S3, SMTP are disabled by default (`*_ENABLED=false`) so the platform boots cleanly out-of-the-box without cloud spend or API keys.
