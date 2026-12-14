# GeoSense AI — System Architecture, RAG Pipeline & Multi-Agent Workflow

## 1. Updated System Architecture Diagram

```mermaid
flowchart LR
    UI["React 18 + TypeScript + Tailwind + MapLibre + Recharts\n(14 Enterprise GIS, Forecast, Health, Gov, Report & Copilot Pages)"]
    API["FastAPI Modular Monolith (/api/v1)\nAuth · Geo · ML · 10d Forecasts · RAG · Health · Gov · AI Reports · Copilot · Alerts"]
    LG["LangGraph 12-Node Multi-Agent Orchestrator\n(6 Specialized Agents + Conditional Routing + Consistency Validation)"]
    RAG["Hybrid RAG Engine\n(ChromaDB + SentenceTransformers + BM25 RRF + SSRF/Injection Guard)"]
    ML["ML & Geospatial Engine\n(500m/100m Downscaling · 10-Day Direct Forecasting · CPCB NAQI · DBSCAN · SHAP)"]
    PDF["ReportLab Platypus PDF Engine\n(Charts · Maps · Tables · Citations · Privacy-Gated Sections)"]
    PG[("PostgreSQL 16 + PostGIS 3.4 / SQLite Fallback\n(31 Tables: 15 Core + 16 Agentic/RAG/Forecast)")]
    Chroma[("ChromaDB Persistent Store\n(./data/chroma)")]
    Redis[("Redis 7 / Memory Fallback\n(User/Version-Isolated Cache + Celery Broker)")]
    Ext["External Providers (Optional)\nGEE · CPCB CSV · OpenAQ · Open-Meteo (10d) · CDS · OSM · Groq LLM"]

    UI <--> API
    API <--> ML
    API <--> LG
    API <--> RAG
    LG <--> ML
    LG <--> RAG
    LG <--> PDF
    LG <--> Ext
    RAG <--> Chroma
    RAG <--> PG
    API <--> PG
    API <--> Redis
    ML <--> Ext
```

## 2. RAG Knowledge Base & Hybrid Retrieval Pipeline

```mermaid
flowchart TD
    SRC["Verified Public Sources\n(PDF · Markdown · TXT · SSRF-Validated Public URLs)"]
    SEC["Security & Validation Gate\n(Extension/Size/PDF Magic Check · SSRF Private-IP Block · Prompt-Injection Neutralizer)"]
    PARSE["Document Loader & Cleaner\n(pypdf Page Preservation · Markdown Heading Extractor · BeautifulSoup)"]
    DEDUP["SHA-256 Deduplication & Versioning\n(knowledge_documents + knowledge_document_versions)"]
    SPLIT["LangChain RecursiveCharacterTextSplitter\n(Configurable RAG_CHUNK_SIZE=800, RAG_CHUNK_OVERLAP=120)"]
    EMB["SentenceTransformers Local Embeddings\n(all-MiniLM-L6-v2 / bge-small-en-v1.5)"]
    VDB[("ChromaDB Persistent Vector Index\n(Cosine Similarity + Metadata)")]
    BM25["BM25Okapi Lexical Index\n(Keyword + Title + Heading Matching)"]
    Q["User / Agent Query + Filters\n(category · jurisdiction · document_id)"]
    RRF["Reciprocal Rank Fusion (RRF) + Lexical Rerank"]
    FENCE["Untrusted Reference Data Fence\n(<untrusted_reference_data> + Citation Metadata)"]
    GEN["Groq LLM Synthesis (or Honest Unavailable State)\n+ Clickable Numbered Citations [1..N]"]

    SRC --> SEC --> PARSE --> DEDUP --> SPLIT
    SPLIT --> EMB --> VDB
    SPLIT --> BM25
    Q --> VDB --> RRF
    Q --> BM25 --> RRF
    RRF --> FENCE --> GEN
```

## 3. LangGraph 12-Node Multi-Agent Workflow

```mermaid
flowchart TD
    S((START)) --> N1["1. Request Validation\n(Skip Personal Prefs if Government Report)"]
    N1 --> N2["2. Environmental Data Retrieval"]
    N2 --> N3["3. Forecast Retrieval"]
    N3 --> N4["4. Agent 1: Environmental Analysis Agent"]
    N4 --> N5["5. Agent 2: Forecast Intelligence Agent\n(Strict ML Service Read — No Invented Numbers)"]
    N5 --> N6["6. Agent 3: RAG Research Agent\n(Hybrid ChromaDB + BM25 · Jurisdiction Filter)"]

    N6 -->|personal or comprehensive| N7["7. Agent 4: Personalized Health Advisory Agent\n(Encrypted Prefs · Medical Disclaimer · Urgent Care)"]
    N6 -->|government| N8["8. Agent 5: Government Policy & Mitigation Agent\n(10 Categories × 4 Horizons · Delhi NCR GRAP Gate)"]
    N7 -->|comprehensive| N8
    N7 -->|personal| N9["9. Agent 6: Master Environmental Report Agent\n(Consolidate Sections A-L · Deduplicate · Preserve Citations)"]
    N8 --> N9

    N9 --> N10["10. Citation & Numerical Consistency Validation\n(Verify ML Forecast Exact Match + Gov Privacy Gate)"]
    N10 --> N11["11. Report Persistence\n(ai_reports · ai_report_sections · ai_report_citations · agent_execution_logs)"]
    N11 --> N12["12. ReportLab PDF Generation\n(Charts · Forecast Table · Action Matrix · Headers/Footers)"]
    N12 --> E((END))
```

## 4. Module Integration with Existing GeoSense AI
- **Zero Breaking Changes:** All 15 original PostGIS/SQLite tables, 41 original `/api/v1` endpoints, spatial downscaling models, tile servers, and 11 original frontend pages remain intact.
- **Shared Core Infrastructure:** New modules reuse `app.core.database` (`SessionLocal`, `Base`), `app.core.cache.cache_service` (extended with user/version/freshness cache keys), `app.api.deps` (`get_current_user`, `require_roles`), `app.repositories.geo_repo.GeoRepository`, and frontend `Primitives.tsx` + `appStore.ts` + `apiClient.ts`.
- **Graceful Degradation:** When `GROQ_API_KEY` is unset, numerical 10-day forecasting, official CPCB AQI calculations, spatial downscaling, hybrid RAG retrieval, deterministic structured reports, PDF/CSV/JSON exports, and forecast alerts continue functioning seamlessly while displaying an honest `not_configured` AI synthesis notice.
