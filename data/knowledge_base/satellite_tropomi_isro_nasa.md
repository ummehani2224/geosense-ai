# ESA Sentinel-5P TROPOMI, ISRO & NASA Satellite Air Quality Remote Sensing Reference

**Publishing Organization:** ESA Copernicus / ISRO NRSC / NASA ARSET
**Publication Date:** 2023-06-15
**Jurisdiction:** Global
**Category:** satellite_documentation
**Source URL:** https://sentinels.copernicus.eu/web/sentinel/missions/sentinel-5p

## Sentinel-5P TROPOMI Tropospheric NO2 Product
The TROPOspheric Monitoring Instrument (TROPOMI) aboard ESA's Copernicus Sentinel-5P satellite provides daily global measurements of tropospheric vertical column density of Nitrogen Dioxide (NO2) in units of **mol/m²** (often converted to molecules/cm²).
- **Native Spatial Footprint:** Approximately **3.5 km × 5.5 km** at nadir (upgraded from 3.5 km × 7 km in August 2019).
- **Level-3 Gridded Products (e.g., Google Earth Engine `COPERNICUS/S5P/OFFL/L3_NO2`):** Resampled to ~0.01° (~1.1 km) grid spacing; resampling does NOT increase the underlying physical sensor resolution.
- **Quality Assurance & Cloud Filtering:** Official retrieval guidance requires filtering pixels with low QA values (`qa_value < 0.75`) or high cloud radiance fraction (`cloud_fraction >= 0.3`), as clouds obscure the lower troposphere and bias NO2 column estimates.

## Satellite Tropospheric Column vs. Ground-Level Surface Concentration
NASA ARSET and peer-reviewed atmospheric chemistry research emphasize a fundamental physical distinction:
- **Satellite NO2 (`mol/m²`):** Vertically integrated column amount of NO2 molecules from the surface to the tropopause.
- **Ground-Level Surface NO2 (`µg/m³`):** Ambient concentration at breathing height (~2–10 m) measured by in-situ analyzers (CPCB CAAQMS, OpenAQ).
- Because the column-to-surface ratio varies strongly with **planetary boundary layer height (PBLH)**, vertical mixing, wind ventilation, photochemistry, and local emission vertical profiles, satellite column density must NEVER be converted to surface concentration using a fixed scalar multiplier.

## Statistical Downscaling & ISRO Remote Sensing Context
In ISRO / NRSC environmental remote sensing workflows (including SIH1734 methodologies), fine-grid surface concentration maps (e.g., 500 m UTM grids) are generated via supervised machine learning models combining coarse satellite observations with meteorological covariates (temperature, relative humidity, wind speed/direction, PBLH, precipitation) and high-resolution geographic proxies (Sentinel-2 NDVI, SRTM elevation, OpenStreetMap road density and built-up indices), validated using spatially grouped cross-validation and chronological holdout splits.
