# GeoSense AI — External API & Credential Setup Guide

All external integrations are **optional** for booting GeoSense AI locally in Demonstration Mode (`DEMO_MODE=true`). Missing optional keys never crash the application; each provider independently reports `configured`, `not_configured`, `available`, `temporarily_unavailable`, or `rate_limited` via `GET /api/v1/system/configuration-status`.

> **Security Rule:** Never commit `.env` files or service-account JSON keys to Git, and never place backend API secrets in `frontend/.env` (`VITE_*` variables are exposed to the browser).

---

## 1. Google Earth Engine (Sentinel-5P, Sentinel-2, SRTM)

1. Register a free non-commercial research project at [code.earthengine.google.com](https://code.earthengine.google.com/) and note your Google Cloud Project ID.
2. Install extended dependencies:
   ```bash
   pip install -r backend/requirements-full.txt
   ```
3. Authenticate locally OR with a service account:
   - **Local application credentials:** run `earthengine authenticate`
   - **Service account:** download your JSON key outside the repo and point `GOOGLE_APPLICATION_CREDENTIALS` to its absolute path.
4. Set in `backend/.env`:
   ```env
   GEE_ENABLED=true
   GEE_PROJECT_ID=your-gee-cloud-project-id
   GOOGLE_APPLICATION_CREDENTIALS=/path/to/gee-service-account.json
   ```

---

## 2. OpenAQ v3 API

1. Create an account at [explore.openaq.org](https://explore.openaq.org/) and generate an OpenAQ v3 API key.
2. Set in `backend/.env`:
   ```env
   OPENAQ_ENABLED=true
   OPENAQ_API_KEY=your_openaq_v3_key
   ```
3. Trigger station discovery via `POST /api/v1/ingestion/jobs` with `{"provider": "openaq", "city_id": 1}`.

---

## 3. CPCB Historical Ground Station Data (CSV Import)

GeoSense AI intentionally does **not** scrape or bypass CPCB authentication or CAPTCHA gates.
1. Download authorized station CSV files from CPCB CCR / official open environmental portals.
2. Format headers to include:
   `station_id,station_name,latitude,longitude,pollutant,measurement_timestamp,concentration,unit,quality_status,data_source`
3. Upload via **Admin & Settings → Authorized CPCB CSV Importer** or CLI:
   ```bash
   python scripts/import_cpcb_csv.py --csv path/to/cpcb_delhi_no2.csv --city-id 1
   ```
   Units in `ppb` for $\text{NO}_2$ are automatically normalized to $\mu\text{g/m}^3$ ($\times 1.88$ at $25^\circ\text{C}, 1\text{ atm}$); duplicates and out-of-range concentrations are validated and reported.

---

## 4. Open-Meteo Weather API

- Enabled by default (`OPEN_METEO_ENABLED=true`) on the free non-commercial endpoint.
- Historical reanalysis uses `https://archive-api.open-meteo.com/v1/archive` and operational weather forecasts use `https://api.open-meteo.com/v1/forecast` — kept strictly separate to prevent forecast leakage.

---

## 5. Copernicus Climate Data Store (Optional ERA5-Land)

1. Register at [cds.climate.copernicus.eu](https://cds.climate.copernicus.eu/) and accept the ERA5 license.
2. Install `backend/requirements-full.txt` (`cdsapi`).
3. Set in `backend/.env`:
   ```env
   CDS_ENABLED=true
   CDS_API_URL=https://cds.climate.copernicus.eu/api
   CDS_API_KEY=your_cds_personal_access_token
   ```

---

## 6. GeoSense Copilot (Optional Groq-Compatible LLM)

1. Generate an API key at [console.groq.com](https://console.groq.com/).
2. Set in `backend/.env`:
   ```env
   GROQ_ENABLED=true
   GROQ_API_KEY=gsk_...
   GROQ_MODEL=llama-3.3-70b-versatile
   ```
3. When unset, GeoSense Copilot gracefully disables generative replies while continuing to expose read-only database summaries and citations.
