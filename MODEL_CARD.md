# GeoSense AI — Model Card

## 1. Model Overview
- **Model Family:** Spatial Downscaling & Surface $\text{NO}_2$ Concentration Estimation Suite (`climatology_baseline`, `satellite_only_linear`, `idw_surface_baseline`, `random_forest`, `xgboost`, `lightgbm`) + Multi-Horizon Forecaster (`forecast_lightgbm`, 24h / 48h / 72h) + Spatial Hotspot Detector (`DBSCAN` + `IsolationForest`).
- **Target Variable:** Ground-level $\text{NO}_2$ concentration ($\mu\text{g/m}^3$) at monitoring stations.
- **Primary Resolution:** 500 m regular metric UTM grid (experimental 100 m grid unlocked only when validation $R^2 \ge 0.25$).
- **Uncertainty Quantification:** Quantile Gradient Boosting (`alpha=0.1` and `alpha=0.9`) producing 80% prediction intervals and per-pixel half-width uncertainty GeoTIFFs.

## 2. Input Features (19 Physical & Spatiotemporal Covariates)
1. Satellite tropospheric $\text{NO}_2$ column density (`mol/m²`)
2. Meteorology: temperature (°C), relative humidity (%), wind speed (m/s), wind direction ($\sin/\cos$), precipitation (mm), planetary boundary layer height (m)
3. Geography: elevation (m), cloud-masked NDVI, OSM road density ($\text{km/km}^2$), urban built-up proxy
4. Space & Time: latitude, longitude, cyclic hour-of-day ($\sin/\cos$), cyclic day-of-year ($\sin/\cos$), Indian meteorological season code

## 3. Validation & Anti-Leakage Protocol
- **Spatial Holdout:** `GroupKFold` grouped strictly by `station_id` (up to 5 folds), ensuring held-out monitoring stations never leak into training folds.
- **Temporal Holdout:** Chronological 80/20 split with preprocessing (`SimpleImputer`, `StandardScaler`) fitted strictly inside training splits.
- **Forecasting Anti-Leakage:** Horizon models (24h, 48h, 72h) use only past/present observed lags (`lag_1`, `lag_2`, `lag_4`, rolling statistics) plus operational forecast meteorology — never future observed pollution or future observed weather.
- **Minimum Data Guardrail:** Training raises `InsufficientTrainingDataError` if fewer than 3 unique monitoring stations or fewer than 30 matched samples are present.

## 4. Intended Use & Out-of-Scope Limitations
- **Intended Use:** Academic research (SIH1734), urban air quality risk mapping, monitoring network gap analysis, and decision support.
- **Out-of-Scope / Limitations:**
  - Do **not** present 500 m estimated rasters as native fine-resolution satellite imagery.
  - Do **not** cite metrics obtained on `synthetic_demo` fixtures as operational real-world accuracy. Re-train on validated historical CPCB + GEE + ERA5 datasets before reporting thesis/publication results.
  - Do **not** interpret SHAP feature importance as proof of emission causality or attribute hotspot polygons to specific industrial plants without source apportionment.
  - Spatial extrapolation to regions with substantially different emission regimes or topography requires local ground stations for calibration.
