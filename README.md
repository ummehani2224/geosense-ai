# GeoSense AI

**Satellite-Based Air Quality Downscaling, 10-Day AQI Forecasting, RAG Knowledge Intelligence & Multi-Agent Environmental Decision Support Platform**

> *Intelligence beyond the visible.*

Inspired by **ISRO Smart India Hackathon 2024 — SIH1734** (*Downscaling of Satellite-Based Air Quality Maps Using AI/ML*), GeoSense AI is an end-to-end geospatial, machine learning, Retrieval-Augmented Generation (RAG), and LangGraph multi-agent environmental intelligence platform built as a B.Tech Computer Science Engineering (AI/ML) major project.

---

## 1. Scientific Scope & Guardrails

- **Pollutant Coverage:** Primary **$\text{NO}_2$** spatial downscaling plus multi-pollutant **$\text{PM}_{2.5}$, $\text{PM}_{10}$, $\text{NO}_2$, $\text{SO}_2$, $\text{CO}$, $\text{O}_3$** 10-day forecasting where validated historical datasets exist.
- **Official Indian AQI (CPCB NAQI, 2014):** Implements exact CPCB pollutant breakpoints and enforces CPCB data sufficiency rules — overall Indian AQI is **never** computed from $\text{NO}_2$ alone and requires at least **3 valid pollutants including $\text{PM}_{2.5}$ or $\text{PM}_{10}$**. When insufficient pollutants exist, individual pollutant sub-indices and an explicit scientific explanation are displayed.
- **Physical Integrity:** Satellite tropospheric $\text{NO}_2$ column density ($\text{mol/m}^2$, Sentinel-5P TROPOMI native footprint $\approx 3.5 \times 5.5\text{ km}$) and ground-level surface concentration ($\mu\text{g/m}^3$) are never conflated or converted via a scalar factor.
- **Honest Data Provenance & AI Availability:** Demonstration datasets are explicitly tagged `synthetic_demo`. When `GROQ_API_KEY` is unset, numerical 10-day forecasts, official CPCB AQI, spatial downscaling, hybrid RAG retrieval, deterministic reports, PDF/CSV/JSON exports, and forecast alerts continue working cleanly while displaying an explicit AI synthesis unavailable state — never fabricating readings, metrics, or AI completions.
- **Privacy & Governance Guardrails:** Optional user health preferences are Fernet-encrypted at rest, strictly excluded from Government reports, and never sent in identifiable form to external LLM providers. CAQM GRAP provisions are strictly gated to **Delhi NCR** jurisdiction only and are never presented as legally binding statutory orders.

---

## 2. System Architecture

```mermaid
flowchart LR
    UI["React 18 + TypeScript + MapLibre + Recharts\n(14 Enterprise GIS, Forecast, Health, Gov, Report & Copilot Pages)"]
    API["FastAPI Modular Monolith (/api/v1)\nAuth · Geo · ML · 10d Forecasts · RAG · Health · Gov · AI Reports · Copilot · Alerts"]
    LG["LangGraph 12-Node Multi-Agent Workflow\n(6 Specialized Agents + Conditional Routing + Consistency Validation)"]
    RAG["Hybrid RAG Engine\n(ChromaDB + SentenceTransformers + BM25 RRF + SSRF/Injection Guard)"]
    ML["ML & Geospatial Engine\n(500m/100m Downscaling · 10-Day Direct Forecasting · CPCB NAQI · DBSCAN · SHAP)"]
    PDF["ReportLab Platypus PDF Publisher\n(Charts · Forecast Tables · Maps · Action Matrix · Citations)"]
    PG[("PostgreSQL 16 + PostGIS 3.4 / SQLite Fallback\n(31 Tables: 15 Core + 16 Agentic/RAG/Forecast)")]
    Chroma[("ChromaDB Persistent Store\n(./data/chroma)")]
    Redis[("Redis 7 / Memory Fallback\n(User/Version-Isolated Cache + Celery Broker)")]

    UI <--> API
    API <--> ML
    API <--> LG
    API <--> RAG
    LG <--> ML
    LG <--> RAG
    LG <--> PDF
    RAG <--> Chroma
    RAG <--> PG
    API <--> PG
    API <--> Redis
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the complete **RAG Pipeline Diagram** and **12-Node LangGraph Multi-Agent Workflow Diagram**, and [docs/DATABASE_SCHEMA.md](docs/DATABASE_SCHEMA.md) for the updated **31-Table ER Diagram**.

---

## 3. Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, Lucide React, MapLibre GL JS, Recharts, TanStack Query, Zustand, React Router, React Hook Form + Zod |
| **Backend** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2, Alembic, GeoAlchemy2, HTTPX, Celery, Redis, Argon2, PyJWT, Cryptography (Fernet), ReportLab |
| **Agentic AI & RAG** | LangGraph (12-node stateful graph), LangChain Text Splitters, ChromaDB (persistent vector store), Sentence Transformers (`all-MiniLM-L6-v2` / `bge-small-en-v1.5`), `rank-bm25` (BM25Okapi + RRF), `pypdf`, BeautifulSoup4, Groq OpenAI-compatible API |
| **Geospatial & ML** | Rasterio (GeoTIFF + XYZ PNG tiles), Shapely, PyProj (WGS84 ↔ UTM), Scikit-learn, XGBoost, LightGBM, PyTorch (optional LSTM), Quantile/Conformal UQ, SHAP, DBSCAN, Isolation Forest |
| **Storage & Infra** | PostgreSQL 16 + PostGIS 3.4 (or SQLite dev fallback), Redis 7, Docker Compose, Nginx, GitHub Actions, Pytest, Vitest, Playwright |

---

## 4. Quick Start & Startup Commands

### Backend Setup, Database Migration, Training & RAG Ingestion (Windows PowerShell)

```powershell
# 1. Configure environment files
copy backend\.env.example backend\.env
copy frontend\.env.example frontend\.env
# Set DATABASE_URL=sqlite:///./geosense_dev.db in backend\.env for zero-Docker local run

# 2. Install Python dependencies (using existing venv or create one)
backend\.venv315\Scripts\python.exe -m pip install -r backend\requirements.txt

# 3. Migrate DB (all 31 tables), seed clearly labelled demo data, train downscaling + 10-day forecast models, and ingest RAG corpus
Set-Location backend
.\.venv315\Scripts\python.exe ..\scripts\migrate_db.py
.\.venv315\Scripts\python.exe ..\scripts\import_sample_data.py
.\.venv315\Scripts\python.exe ..\scripts\train_models.py --city "Delhi NCR" --run-inference
.\.venv315\Scripts\python.exe ..\scripts\train_models.py --city "Bhopal"
.\.venv315\Scripts\python.exe ..\scripts\ingest_knowledge_base.py

# 4. Start FastAPI backend
.\.venv315\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### Frontend Startup

```powershell
Set-Location frontend
npm install
npm run dev
```

- **Frontend:** `http://localhost:5173`
- **Backend API & OpenAPI Docs:** `http://localhost:8000/docs`

### Local Demonstration Accounts (Development Only)

- **Researcher:** `demo@geosense.ai` / `DemoGeoSense#2026`
- **Administrator:** `admin@geosense.ai` / `AdminGeoSense#2026`
- **Environmental Analyst:** `analyst@geosense.ai` / `AnalystGeoSense#2026`
- **Viewer:** `viewer@geosense.ai` / `ViewerGeoSense#2026`

---

## 5. Key Platform Capabilities & Versioned REST APIs

- **10-Day AQI Forecasting (`/api/v1/forecasts/*`):** `GET /10-day`, `GET /daily`, `GET /models`, `GET /metrics`, `POST /train` — direct multi-horizon forecasting (24h, 48h, 3d, 5d, 7d, 10d) comparing Persistence, Random Forest, XGBoost, and LightGBM via chronological rolling-origin backtesting + conformal 80% prediction intervals + official CPCB NAQI calculation.
- **RAG Knowledge Base (`/api/v1/knowledge/*`):** `POST /documents`, `GET /documents`, `DELETE /documents/{id}`, `POST /reindex`, `POST /search` — curated verified public environmental documents (WHO AQG 2021, CPCB NAQI 2014, India NAAQS/NCAP, CAQM GRAP for Delhi NCR, ESA Sentinel-5P / ISRO / NASA, Public Health Guidance, GeoSense Model Docs) indexed in ChromaDB + BM25 hybrid retrieval with SSRF, upload validation, and prompt-injection neutralization.
- **Personal Health Advisor (`/api/v1/health/*`):** `GET/PUT/DELETE /preferences`, `GET /advisory` — optional Fernet-encrypted exposure preferences, 10-day activity awareness calendar, indoor air/mask guidance, individual emission reduction actions, and mandatory medical disclaimers.
- **Government Intelligence (`/api/v1/government/*`):** `GET /analysis`, `GET /recommendations`, `POST /action-plan`, `PATCH /actions/{id}` — 10-category × 4-horizon municipal action matrix, hotspot prioritization, monitoring coverage gaps, jurisdiction-gated GRAP logic, and authorized status tracking (`proposed` → `planned` → `in_progress` → `completed`).
- **AI Report Studio (`/api/v1/ai-reports/*`):** `POST /generate`, `GET /`, `GET /{id}`, `GET /{id}/pdf`, `GET /{id}/csv`, `GET /{id}/citations`, `POST /{id}/regenerate-section` — 12-node LangGraph 6-agent workflow generating Personal, Government (PHI-excluded), or Comprehensive (Sections A–L) reports with ReportLab PDF charts/tables/maps, CSV forecast export, JSON export, and immutable numerical consistency.
- **GeoSense RAG Copilot (`/api/v1/copilot/*`):** `POST /chat`, `GET /conversations`, `GET /conversations/{id}` — query-routed assistant combining live environmental DB, 10-day forecasts, PostGIS hotspots, and hybrid RAG with persisted conversation history and clickable Source Citation Drawer.
- **Extended Forecast Alerts (`/api/v1/alerts/*`):** `GET/PUT /alerts/preferences`, `GET /alerts/notifications`, `POST /alerts/evaluate-forecasts` — forecast AQI/pollutant threshold alerts, high-pollution day notices, freshness alerts, cooldown deduplication, and forecast uncertainty notices.

---

## 6. Automated Tests & Experimental Evaluation

**Backend Pytest Suite (22 tests — Auth/RBAC, Geo/CPCB Imports, ML Downscaling, 10-Day AQI Forecasting, RAG Security/Retrieval, 6-Agent LangGraph Reports, Copilot & Alerts):**
```powershell
backend\.venv315\Scripts\python.exe -m pytest backend\tests -v
```

**Frontend TypeScript, Vitest (8 tests) & Production Build:**
```powershell
Set-Location frontend
npm run typecheck
npm run test -- --run
npm run build
```

**Experimental RAG & Report Generation Evaluation Benchmark:**
```powershell
Set-Location backend
.\.venv315\Scripts\python.exe ..\scripts\evaluate_rag_and_reports.py
```

---

## 7. Documentation Index

- [UPGRADE_IMPLEMENTATION_PLAN.md](UPGRADE_IMPLEMENTATION_PLAN.md) — Upgrade architecture & phased roadmap
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — System architecture, RAG pipeline & 12-node LangGraph multi-agent diagrams
- [docs/DATABASE_SCHEMA.md](docs/DATABASE_SCHEMA.md) — Updated 31-table PostGIS/SQLite ER diagram & migrations
- [DATA_SOURCES.md](DATA_SOURCES.md) — Dataset provenance, native resolutions & licenses
- [MODEL_CARD.md](MODEL_CARD.md) — Scientific model card, validation metrics & limitations
- [docs/API_SETUP.md](docs/API_SETUP.md) — External provider credential setup (Groq, GEE, OpenAQ, Open-Meteo, CDS)
- [docs/ML_METHODOLOGY.md](docs/ML_METHODOLOGY.md) — Downscaling, forecasting, hotspots & XAI methodology
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) — Production Docker, Nginx HTTPS & VM deployment
