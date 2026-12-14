# GeoSense AI — Data Sources & Provenance

| Provider | Dataset Identifier | Physical Variable & Unit | Native Spatial / Temporal Resolution | License & Attribution | Status Without Keys |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Google Earth Engine (ESA Copernicus)** | `COPERNICUS/S5P/OFFL/L3_NO2` | Tropospheric $\text{NO}_2$ vertical column density ($\text{mol/m}^2$) | Native TROPOMI footprint $\approx 3.5 \times 5.5\text{ km}$ (L3 grid $\approx 1.1\text{ km}$), daily overpass | Copernicus Sentinel Data Terms (open access) | `not_configured` (graceful) |
| **Google Earth Engine (ESA Copernicus)** | `COPERNICUS/S2_SR_HARMONIZED` | Surface Reflectance → Cloud-masked NDVI (dimensionless, $[-1, 1]$) | 10 m (B4/B8), 5-day revisit | Copernicus Sentinel Data Terms | `not_configured` |
| **Google Earth Engine (USGS)** | `USGS/SRTMGL1_003` | Digital Elevation Model (m) | 30 m static | Public Domain (USGS/NASA) | `not_configured` |
| **CPCB India (CSV Import)** | Authorized historical CPCB station CSV | Ground-level $\text{NO}_2$ ($\mu\text{g/m}^3$, normalized from ppb if needed) | Point stations, hourly / 15-min | CPCB Public Environmental Data | `available` (manual CSV upload) |
| **OpenAQ v3** | `https://api.openaq.org/v3` | Ground-level $\text{NO}_2$ ($\mu\text{g/m}^3$) | Point stations, hourly | CC-BY 4.0 / provider-specific | `not_configured` |
| **Open-Meteo** | Archive (`/v1/archive`) & Forecast (`/v1/forecast`) | Temp (°C), RH (%), Wind speed/dir (m/s, °), Precip (mm), Pressure (hPa), BLH (m) | ~9–25 km grid, hourly (historical reanalysis strictly separated from operational forecast) | CC-BY 4.0 | `configured` (keyless free tier) |
| **Copernicus CDS** | `reanalysis-era5-single-levels` | Historical meteorological reanalysis + boundary layer height (NetCDF/GRIB) | ~31 km / ~9 km (ERA5-Land), hourly | Copernicus License | `not_configured` |
| **OpenStreetMap** | Overpass / Geofabrik Extracts | Road network density ($\text{km/km}^2$), built-up proxy | Vector (cached locally) | ODbL 1.0 — © OpenStreetMap contributors | `available` (cached) |
| **GeoSense Local Demo Fixture** | `geosense_demo` (`quality_flag="synthetic_demo"`) | Synthetic ground & coarse column sample dataset for **Delhi NCR** and **Bhopal** | 8 Delhi + 4 Bhopal stations, 12-day 6-hourly series | MIT (Local development only — **NOT real observations**) | `available` when `DEMO_MODE=true` |

## Temporal & Spatial Matching Rules
1. All internal timestamps are normalized to explicit **UTC** (`timezone.utc`) and formatted to regional timezone (`Asia/Kolkata`) on display.
2. Geographic API payloads use **WGS84 (`EPSG:4326`)**; metric 500 m / 100 m grids, geodesic areas, and DBSCAN cluster radii (`eps_meters`) are computed in the local **WGS84 UTM projection** (e.g. `EPSG:32643` for Delhi NCR and Bhopal).
3. Observations lacking matched satellite column coverage are excluded from supervised downscaling training rather than silently filled with fabricated values.
