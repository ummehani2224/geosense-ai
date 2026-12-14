# GeoSense AI — Machine Learning & Geospatial Methodology

## 1. Problem Formulation (SIH1734)

Sentinel-5P TROPOMI provides daily tropospheric $\text{NO}_2$ column density ($\text{mol/m}^2$) at a native footprint of approximately $3.5 \times 5.5\text{ km}$ (Level-3 gridded near $1.1\text{ km}$), whereas urban air quality planning requires ground-level $\text{NO}_2$ surface concentration ($\mu\text{g/m}^3$) at sub-kilometre granularity.

Because vertical column density depends on planetary boundary layer height (BLH), vertical mixing, wind advection, chemistry, and local traffic emissions, a scalar unit conversion is physically invalid. GeoSense AI trains supervised multivariate regression models:

$$\hat{y}_{\text{NO}_2}(s, t) = f_\theta\Big(C_{\text{S5P}}(s, t),\; \mathbf{M}(s, t),\; \mathbf{G}(s),\; \boldsymbol{\tau}(t)\Big)$$

where:
- $C_{\text{S5P}}(s, t)$ is QA-filtered tropospheric $\text{NO}_2$ column density ($\text{mol/m}^2$) sampled at location $s$ and time $t$,
- $\mathbf{M}(s, t)$ is meteorology (temperature, humidity, wind speed, $\sin/\cos$ wind direction, precipitation, BLH),
- $\mathbf{G}(s)$ is geographic covariates (SRTM elevation, cloud-masked Sentinel-2 NDVI, OSM road density, urban built-up proxy, coordinates),
- $\boldsymbol{\tau}(t)$ encodes cyclic hour-of-day, cyclic day-of-year, and Indian meteorological season.

---

## 2. Models & Baselines

### Model A — Spatial Downscaling & Surface Estimation
1. **Climatology / Mean Baseline:** Predicts training-set mean $\mu_{\text{train}}$.
2. **Satellite-Only Linear Baseline:** Ridge regression using only $C_{\text{S5P}}(s, t)$.
3. **Surface IDW Interpolation Baseline:** Inverse-distance weighting ($p = 2$) across held-in monitoring stations.
4. **Random Forest Regressor** (Scikit-learn `Pipeline` with median imputer fit strictly on train folds).
5. **XGBoost Regressor** (`max_depth=5`, `learning_rate=0.06`, `subsample=0.85`).
6. **LightGBM Regressor** (`num_leaves=24`, `max_depth=6`, `learning_rate=0.06`).
7. **Optional PyTorch Spatial Residual MLP:** Scaffolded in [train_pipeline.py](../ml/training/train_pipeline.py).

> **Scientific Integrity Rule:** GeoSense AI never trains an image super-resolution network using interpolated satellite maps as synthetic high-resolution ground truth. Every model is trained strictly on real matched station observations.

### Model B — Multi-Horizon Forecasting (24h, 48h, 72h)
- Trains separate horizon-specific LightGBM models using strictly causal lag features (`lag_1`, `lag_2`, `lag_4`), rolling mean/std, cyclic hour features, and operational forecast weather aligned to $t + h$.
- Benchmarked separately per horizon against a **Persistence Baseline** ($\hat{y}_{t+h} = y_t$).

### Model C — Spatial Hotspot & Anomaly Detection
- Projects grid cells exceeding the configurable threshold ($\mu\text{g/m}^3$) into local **WGS84 UTM** (`EPSG:32643` for Delhi NCR & Bhopal) and applies **DBSCAN** (`eps=2500 m`) so clustering radii are physically metric rather than distorted degrees.
- Applies **Isolation Forest** (`contamination=0.05`) to flag anomalous concentration cells.
- Computes persistence scores across repeated detections without claiming unverified facility-level source attribution.

### Model D — Explainability & Uncertainty Quantification
- **SHAP Global Feature Attributions:** Computed via `shap.TreeExplainer` (with deterministic tree-gain fallback when `shap` is not installed).
- **Uncertainty Estimation:** Dual Quantile Gradient Boosting (`alpha=0.1` and `alpha=0.9`) generates pixel-level 80% half-width uncertainty rasters alongside empirical coverage verification on the temporal holdout set.

---

## 3. Validation Strategy & Leakage Prevention
- **Spatial Holdout (`GroupKFold` by `station_id`):** Evaluates generalization to *unseen monitoring locations*.
- **Temporal Holdout (Chronological 80/20):** Evaluates generalization to *future dates* with zero random shuffling across time.
- **Pipeline Isolation:** Imputers and scalers are fit inside each fold / training split only.
- **100 m Experimental Grid Gate:** The experimental 100 m grid is automatically rejected by the backend unless the active model achieves validation $R^2 \ge 0.25$.
