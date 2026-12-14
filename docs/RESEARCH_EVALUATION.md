# GeoSense AI — Research Evaluation Protocol

## 1. Benchmark Structure

Every training run (`scripts/train_models.py` or `POST /api/v1/training/jobs`) evaluates **all baselines and candidate ML ensembles on identical matched station-level ground truth** ($\mu\text{g/m}^3$), persisting full JSON evaluation artifacts under `ml/artifacts/downscaling_<version>/*_metrics.json` and registering them in the `ml_models` table.

### Metrics Reported (All Computed from Real Holdout Predictions)
| Metric | Formula | Scientific Purpose |
| :--- | :--- | :--- |
| **MAE** | $\frac{1}{n}\sum |y_i - \hat{y}_i|$ | Average absolute concentration error ($\mu\text{g/m}^3$) |
| **RMSE** | $\sqrt{\frac{1}{n}\sum (y_i - \hat{y}_i)^2}$ | Penalizes large errors during peak pollution episodes |
| **$R^2$** | $1 - \frac{\sum (y_i - \hat{y}_i)^2}{\sum (y_i - \bar{y})^2}$ | Fraction of variance explained |
| **MBE** | $\frac{1}{n}\sum (\hat{y}_i - y_i)$ | Detects systematic over-prediction ($>0$) or under-prediction ($<0$) |
| **80% Interval Coverage** | $\frac{1}{n}\sum \mathbb{1}[q_{0.1,i} \le y_i \le q_{0.9,i}]$ | Empirical calibration of quantile uncertainty bands |

---

## 2. Reproducing Experimental Results for Major Project Defense

1. **Ingest Real Ground Truth:** Import validated multi-month CPCB station CSV files for Delhi NCR (`scripts/import_cpcb_csv.py`).
2. **Sync Satellite & Meteorology:** Configure GEE (`COPERNICUS/S5P/OFFL/L3_NO2`, `COPERNICUS/S2_SR_HARMONIZED`) and Open-Meteo / Copernicus ERA5-Land historical archives.
3. **Build Versioned Training Manifest:**
   ```bash
   python ml/preprocessing/build_dataset.py --city-id 1 --output-csv data/processed/delhi_no2_matched.csv
   ```
4. **Run Comparative Suite:**
   ```bash
   python scripts/train_models.py --city "Delhi NCR" --run-inference
   ```
5. **Inspect Artifacts in UI:** Navigate to **Research & Model Performance** (`/app/research`) to view the baseline comparison table, spatial vs. temporal validation scores, actual-vs-predicted scatter plot, residual histogram, SHAP global feature importance, and export the JSON Model Card.

> **Academic Integrity Note:** Never report `synthetic_demo` metrics as empirical Delhi NCR air quality results. The platform explicitly flags `is_demonstration_data: true` inside `dataset_metadata` whenever demo records are present.
