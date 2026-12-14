from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app.core.config import get_settings
from app.geospatial.grid import generate_metric_grid
from app.geospatial.rasters import sample_raster_lonlat, write_geotiff
from app.ml.features import DOWNSCALING_FEATURES, encode_season

MIN_STATIONS_REQUIRED = 3
MIN_SAMPLES_REQUIRED = 30
RANDOM_SEED = 42


class InsufficientTrainingDataError(ValueError):
    """Raised when there are too few monitoring stations or observations to train a valid model."""


def compute_regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    y_t = np.asarray(y_true, dtype=np.float64)
    y_p = np.asarray(y_pred, dtype=np.float64)
    mae = float(mean_absolute_error(y_t, y_p))
    rmse = float(np.sqrt(mean_squared_error(y_t, y_p)))
    r2 = float(r2_score(y_t, y_p)) if len(y_t) > 1 and np.std(y_t) > 1e-9 else 0.0
    mbe = float(np.mean(y_p - y_t))
    return {
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "r2": round(r2, 4),
        "mbe": round(mbe, 4),
    }


def _idw_predict(
    train_coords: np.ndarray,
    train_y: np.ndarray,
    test_coords: np.ndarray,
    power: float = 2.0,
) -> np.ndarray:
    """Inverse-Distance Weighting baseline using held-in station coordinates only."""
    preds = np.empty(len(test_coords), dtype=np.float64)
    for i, pt in enumerate(test_coords):
        dists = np.linalg.norm(train_coords - pt, axis=1)
        dists = np.maximum(dists, 1e-6)
        weights = 1.0 / (dists**power)
        preds[i] = float(np.sum(weights * train_y) / np.sum(weights))
    return preds


def _build_estimator(model_type: str) -> Any:
    if model_type == "satellite_only_linear":
        return Pipeline([("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler()), ("reg", Ridge(alpha=1.0))])
    if model_type == "random_forest":
        return Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                (
                    "reg",
                    RandomForestRegressor(
                        n_estimators=140,
                        max_depth=12,
                        min_samples_leaf=2,
                        random_state=RANDOM_SEED,
                        n_jobs=-1,
                    ),
                ),
            ]
        )
    if model_type == "xgboost":
        from xgboost import XGBRegressor

        return Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                (
                    "reg",
                    XGBRegressor(
                        n_estimators=160,
                        max_depth=5,
                        learning_rate=0.06,
                        subsample=0.85,
                        colsample_bytree=0.85,
                        random_state=RANDOM_SEED,
                        n_jobs=1,
                        verbosity=0,
                    ),
                ),
            ]
        )
    if model_type == "lightgbm":
        from lightgbm import LGBMRegressor

        return Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                (
                    "reg",
                    LGBMRegressor(
                        n_estimators=160,
                        max_depth=6,
                        learning_rate=0.06,
                        num_leaves=24,
                        subsample=0.85,
                        colsample_bytree=0.85,
                        random_state=RANDOM_SEED,
                        verbose=-1,
                    ),
                ),
            ]
        )
    raise ValueError(f"Unsupported downscaling model_type '{model_type}'.")


def _compute_shap_importance(pipeline: Pipeline, X_sample: pd.DataFrame) -> list[dict[str, Any]]:
    """Compute real SHAP global mean |SHAP| feature importance using TreeExplainer when supported."""
    reg = pipeline.named_steps["reg"]
    imputer = pipeline.named_steps["imputer"]
    X_imp = imputer.transform(X_sample)
    feature_names = list(X_sample.columns)

    try:
        import shap

        if hasattr(reg, "feature_importances_"):
            explainer = shap.TreeExplainer(reg)
            sample_slice = X_imp[: min(200, len(X_imp))]
            shap_vals = explainer.shap_values(sample_slice)
            mean_abs = np.mean(np.abs(np.asarray(shap_vals)), axis=0)
            return sorted(
                [
                    {
                        "feature": name,
                        "mean_abs_shap": round(float(val), 4),
                        "method": "shap_tree_explainer",
                    }
                    for name, val in zip(feature_names, mean_abs, strict=False)
                ],
                key=lambda d: d["mean_abs_shap"],
                reverse=True,
            )
    except Exception:
        pass

    if hasattr(reg, "feature_importances_"):
        importances = reg.feature_importances_
        return sorted(
            [
                {
                    "feature": name,
                    "mean_abs_shap": round(float(val), 4),
                    "method": "tree_gain_fallback",
                }
                for name, val in zip(feature_names, importances, strict=False)
            ],
            key=lambda d: d["mean_abs_shap"],
            reverse=True,
        )
    return []


def train_and_evaluate_downscaling_suite(
    df: pd.DataFrame,
    dataset_metadata: dict[str, Any],
    model_types: list[str] | None = None,
    version_tag: str | None = None,
    artifact_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Train baselines and ML ensembles with strict spatial GroupKFold + temporal holdout validation."""
    if df.empty or df["station_id"].nunique() < MIN_STATIONS_REQUIRED or len(df) < MIN_SAMPLES_REQUIRED:
        raise InsufficientTrainingDataError(
            f"Insufficient validated training data: found {len(df)} samples across "
            f"{df['station_id'].nunique() if not df.empty else 0} stations. "
            f"At least {MIN_SAMPLES_REQUIRED} matched samples across {MIN_STATIONS_REQUIRED} stations are required."
        )

    ordered = df.sort_values("observed_at").reset_index(drop=True)
    X_all = ordered[DOWNSCALING_FEATURES].copy()
    y_all = ordered["target_no2_ug_m3"].to_numpy(dtype=np.float64)
    groups = ordered["station_id"].to_numpy()
    coords = ordered[["longitude", "latitude"]].to_numpy(dtype=np.float64)

    # Chronological temporal holdout (80% train / 20% future test)
    split_idx = max(int(len(ordered) * 0.8), 1)
    if split_idx >= len(ordered):
        split_idx = len(ordered) - 1
    X_train_t, X_test_t = X_all.iloc[:split_idx], X_all.iloc[split_idx:]
    y_train_t, y_test_t = y_all[:split_idx], y_all[split_idx:]
    coords_train_t, coords_test_t = coords[:split_idx], coords[split_idx:]

    n_splits = min(5, int(ordered["station_id"].nunique()))
    gkf = GroupKFold(n_splits=n_splits)

    selected = model_types or [
        "climatology_baseline",
        "satellite_only_linear",
        "idw_surface_baseline",
        "random_forest",
        "xgboost",
        "lightgbm",
    ]
    version = version_tag or datetime.now(timezone.utc).strftime("v%Y%m%d_%H%M%S")
    out_dir = (artifact_dir or get_settings().artifact_root) / f"downscaling_{version}"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Fit quantile uncertainty regressors on training split for empirical coverage + full data for inference
    q10_eval = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("reg", GradientBoostingRegressor(loss="quantile", alpha=0.1, n_estimators=90, max_depth=4, random_state=RANDOM_SEED)),
        ]
    )
    q90_eval = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("reg", GradientBoostingRegressor(loss="quantile", alpha=0.9, n_estimators=90, max_depth=4, random_state=RANDOM_SEED)),
        ]
    )
    q10_eval.fit(X_train_t, y_train_t)
    q90_eval.fit(X_train_t, y_train_t)
    lower_t = q10_eval.predict(X_test_t)
    upper_t = q90_eval.predict(X_test_t)
    coverage_80 = float(np.mean((y_test_t >= lower_t) & (y_test_t <= upper_t)))
    mean_width_80 = float(np.mean(np.maximum(upper_t - lower_t, 0.0)))

    q10_full = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("reg", GradientBoostingRegressor(loss="quantile", alpha=0.1, n_estimators=90, max_depth=4, random_state=RANDOM_SEED)),
        ]
    )
    q90_full = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("reg", GradientBoostingRegressor(loss="quantile", alpha=0.9, n_estimators=90, max_depth=4, random_state=RANDOM_SEED)),
        ]
    )
    q10_full.fit(X_all, y_all)
    q90_full.fit(X_all, y_all)

    results: list[dict[str, Any]] = []
    for m_type in selected:
        spatial_oof = np.zeros_like(y_all)
        temporal_pred = np.zeros_like(y_test_t)
        final_model: Any = None
        used_features = DOWNSCALING_FEATURES

        if m_type == "climatology_baseline":
            for tr, va in gkf.split(X_all, y_all, groups):
                spatial_oof[va] = float(np.mean(y_all[tr]))
            temporal_pred[:] = float(np.mean(y_train_t))
            final_model = {"type": "climatology_mean", "mean": float(np.mean(y_all))}
            used_features = []
        elif m_type == "idw_surface_baseline":
            for tr, va in gkf.split(X_all, y_all, groups):
                spatial_oof[va] = _idw_predict(coords[tr], y_all[tr], coords[va])
            temporal_pred = _idw_predict(coords_train_t, y_train_t, coords_test_t)
            final_model = {"type": "idw", "coords": coords.tolist(), "values": y_all.tolist()}
            used_features = ["longitude", "latitude"]
        elif m_type == "satellite_only_linear":
            used_features = ["satellite_no2_mol_m2"]
            for tr, va in gkf.split(X_all, y_all, groups):
                est = _build_estimator(m_type)
                est.fit(X_all.iloc[tr][used_features], y_all[tr])
                spatial_oof[va] = est.predict(X_all.iloc[va][used_features])
            est_t = _build_estimator(m_type)
            est_t.fit(X_train_t[used_features], y_train_t)
            temporal_pred = est_t.predict(X_test_t[used_features])
            final_model = _build_estimator(m_type)
            final_model.fit(X_all[used_features], y_all)
        else:
            for tr, va in gkf.split(X_all, y_all, groups):
                est = _build_estimator(m_type)
                est.fit(X_all.iloc[tr], y_all[tr])
                spatial_oof[va] = est.predict(X_all.iloc[va])
            est_t = _build_estimator(m_type)
            est_t.fit(X_train_t, y_train_t)
            temporal_pred = est_t.predict(X_test_t)
            final_model = _build_estimator(m_type)
            final_model.fit(X_all, y_all)

        spatial_metrics = compute_regression_metrics(y_all, spatial_oof)
        temporal_metrics = compute_regression_metrics(y_test_t, temporal_pred)

        residuals = y_test_t - temporal_pred
        hist_counts, hist_edges = np.histogram(residuals, bins=10)
        residual_hist = [
            {
                "bin_start": round(float(hist_edges[i]), 2),
                "bin_end": round(float(hist_edges[i + 1]), 2),
                "count": int(hist_counts[i]),
            }
            for i in range(len(hist_counts))
        ]
        scatter_samples = [
            {"actual": round(float(a), 2), "predicted": round(float(p), 2)}
            for a, p in zip(y_test_t[:120], temporal_pred[:120], strict=False)
        ]

        shap_importance = (
            _compute_shap_importance(final_model, X_all)
            if isinstance(final_model, Pipeline) and m_type in {"random_forest", "xgboost", "lightgbm"}
            else []
        )

        bundle_path = out_dir / f"{m_type}.joblib"
        joblib.dump(
            {
                "model_type": m_type,
                "model": final_model,
                "q10_model": q10_full,
                "q90_model": q90_full,
                "features": used_features,
                "all_features": DOWNSCALING_FEATURES,
                "version": version,
                "trained_at": datetime.now(timezone.utc).isoformat(),
            },
            bundle_path,
        )

        metrics_payload = {
            "primary_unit": "ug/m3",
            "mae": temporal_metrics["mae"],
            "rmse": temporal_metrics["rmse"],
            "r2": temporal_metrics["r2"],
            "mbe": temporal_metrics["mbe"],
            "spatial_validation": {
                "method": f"{n_splits}-fold Station-Grouped CV (GroupKFold)",
                **spatial_metrics,
            },
            "temporal_validation": {
                "method": "80/20 Chronological Holdout (no future leakage)",
                **temporal_metrics,
            },
            "uncertainty": {
                "method": "Quantile Gradient Boosting (10th–90th percentile interval)",
                "empirical_coverage_80pct": round(coverage_80, 4),
                "mean_interval_width_ug_m3": round(mean_width_80, 3),
            },
            "scatter_samples": scatter_samples,
            "residual_distribution": residual_hist,
            "shap_importance": shap_importance,
            "dataset_metadata": dataset_metadata,
            "training_samples": int(len(X_train_t)),
            "test_samples": int(len(X_test_t)),
            "random_seed": RANDOM_SEED,
        }
        metrics_json_path = out_dir / f"{m_type}_metrics.json"
        metrics_json_path.write_text(json.dumps(metrics_payload, indent=2, default=str), encoding="utf-8")

        results.append(
            {
                "model_name": f"GeoSense NO2 Downscaling ({m_type.replace('_', ' ').title()})",
                "model_type": m_type,
                "version": version,
                "artifact_uri": str(bundle_path),
                "dataset_version": f"{dataset_metadata.get('city_name', 'region')}_{len(ordered)}obs_{version}",
                "evaluation_metrics": metrics_payload,
                "feature_schema": {"features": used_features, "target": "ground_no2_ug_m3"},
            }
        )
    return results


def run_fine_grid_inference(
    artifact_uri: str,
    wgs84_bounds: tuple[float, float, float, float],
    satellite_raster_uri: str | None,
    weather_context: dict[str, float],
    target_time: datetime,
    output_dir: Path,
    grid_resolution_m: int = 500,
    station_covariate_anchors: list[dict[str, float]] | None = None,
) -> dict[str, Any]:
    """Run batch inference on a metric grid and export prediction + uncertainty GeoTIFFs."""
    bundle_path = Path(artifact_uri)
    if not bundle_path.exists():
        raise FileNotFoundError(f"Trained model artifact not found at '{artifact_uri}'.")
    bundle = joblib.load(bundle_path)
    model = bundle["model"]
    model_type = bundle["model_type"]
    q10_model = bundle.get("q10_model")
    q90_model = bundle.get("q90_model")

    grid = generate_metric_grid(wgs84_bounds, resolution_m=grid_resolution_m, max_cells=12000)
    lons = grid["lons"]
    lats = grid["lats"]
    n_cells = len(lons)

    # Sample coarse satellite NO2 column density at each fine grid cell
    sat_vals = np.full(n_cells, float(weather_context.get("default_sat_no2_mol_m2", 0.00014)), dtype=np.float64)
    if satellite_raster_uri and Path(satellite_raster_uri).exists():
        import rasterio
        from rasterio.crs import CRS
        from rasterio.warp import transform as warp_transform

        with rasterio.open(satellite_raster_uri) as src:
            xs, ys = warp_transform(CRS.from_epsg(4326), src.crs, lons.tolist(), lats.tolist())
            sampled = np.array([v[0] for v in src.sample(zip(xs, ys, strict=False))], dtype=np.float64)
            valid = np.isfinite(sampled) & (sampled > -999.0) & (sampled >= 0.0)
            if np.any(valid):
                median_valid = float(np.median(sampled[valid]))
                sat_vals = np.where(valid, sampled, median_valid)

    # Smoothly interpolate known station geographic covariates (elevation, NDVI, road density, built-up) via IDW
    elev = np.full(n_cells, 215.0, dtype=np.float64)
    ndvi = np.full(n_cells, 0.24, dtype=np.float64)
    road_d = np.full(n_cells, 6.2, dtype=np.float64)
    built_up = np.full(n_cells, 0.58, dtype=np.float64)
    if station_covariate_anchors:
        a_coords = np.array([[a["longitude"], a["latitude"]] for a in station_covariate_anchors], dtype=np.float64)
        cell_coords = np.column_stack([lons, lats])
        dists = np.linalg.norm(cell_coords[:, None, :] - a_coords[None, :, :], axis=2)
        weights = 1.0 / np.maximum(dists, 1e-4) ** 2
        weights /= np.sum(weights, axis=1, keepdims=True)
        elev = weights @ np.array([a.get("elevation_m", 215.0) for a in station_covariate_anchors])
        ndvi = weights @ np.array([a.get("ndvi", 0.24) for a in station_covariate_anchors])
        road_d = weights @ np.array([a.get("road_density_km_km2", 6.2) for a in station_covariate_anchors])
        built_up = weights @ np.array([a.get("built_up_proxy", 0.58) for a in station_covariate_anchors])

    ts = target_time if target_time.tzinfo else target_time.replace(tzinfo=timezone.utc)
    hour_rad = 2.0 * np.pi * ts.hour / 24.0
    doy_rad = 2.0 * np.pi * ts.timetuple().tm_yday / 365.25
    wdir_rad = np.radians(float(weather_context.get("wind_direction", 280.0)))

    X_grid = pd.DataFrame(
        {
            "satellite_no2_mol_m2": sat_vals,
            "temperature_c": float(weather_context.get("temperature", 24.0)),
            "humidity_pct": float(weather_context.get("humidity", 55.0)),
            "wind_speed_ms": float(weather_context.get("wind_speed", 2.5)),
            "wind_dir_sin": float(np.sin(wdir_rad)),
            "wind_dir_cos": float(np.cos(wdir_rad)),
            "precipitation_mm": float(weather_context.get("precipitation", 0.0)),
            "boundary_layer_height_m": float(weather_context.get("boundary_layer_height", 620.0)),
            "elevation_m": elev,
            "ndvi": ndvi,
            "road_density_km_km2": road_d,
            "built_up_proxy": built_up,
            "latitude": lats,
            "longitude": lons,
            "hour_sin": float(np.sin(hour_rad)),
            "hour_cos": float(np.cos(hour_rad)),
            "day_of_year_sin": float(np.sin(doy_rad)),
            "day_of_year_cos": float(np.cos(doy_rad)),
            "season_code": encode_season(ts.month),
        }
    )

    if model_type == "climatology_baseline":
        preds = np.full(n_cells, float(model["mean"]), dtype=np.float64)
    elif model_type == "idw_surface_baseline":
        preds = _idw_predict(
            np.array(model["coords"], dtype=np.float64),
            np.array(model["values"], dtype=np.float64),
            np.column_stack([lons, lats]),
        )
    elif model_type == "satellite_only_linear":
        preds = model.predict(X_grid[["satellite_no2_mol_m2"]])
    else:
        preds = model.predict(X_grid[DOWNSCALING_FEATURES])

    preds = np.clip(preds, 1.0, 500.0)
    if q10_model is not None and q90_model is not None:
        q10 = q10_model.predict(X_grid[DOWNSCALING_FEATURES])
        q90 = q90_model.predict(X_grid[DOWNSCALING_FEATURES])
        uncertainty = np.maximum((q90 - q10) / 2.0, 1.5)
    else:
        uncertainty = np.full(n_cells, 8.0, dtype=np.float64)

    h, w = grid["height"], grid["width"]
    pred_2d = preds.reshape((h, w))
    unc_2d = uncertainty.reshape((h, w))

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    pred_path = output_dir / f"no2_downscaled_{grid_resolution_m}m_{stamp}.tif"
    unc_path = output_dir / f"no2_uncertainty_{grid_resolution_m}m_{stamp}.tif"

    write_geotiff(
        pred_path,
        pred_2d,
        wgs84_bounds,
        tags={"pollutant": "NO2", "unit": "ug/m3", "model_type": model_type, "resolution_m": grid_resolution_m},
    )
    write_geotiff(
        unc_path,
        unc_2d,
        wgs84_bounds,
        tags={"pollutant": "NO2_uncertainty_halfwidth", "unit": "ug/m3", "interval": "80pct"},
    )

    return {
        "raster_uri": str(pred_path),
        "uncertainty_raster_uri": str(unc_path),
        "grid_2d": pred_2d,
        "lons": lons,
        "lats": lats,
        "metadata": {
            "unit": "ug/m3",
            "physical_quantity": "estimated_surface_NO2_concentration",
            "requested_resolution_m": grid_resolution_m,
            "effective_resolution_m": grid["effective_resolution_m"],
            "utm_epsg": grid["epsg"],
            "width": w,
            "height": h,
            "wgs84_bounds": list(wgs84_bounds),
            "mean_ug_m3": round(float(np.mean(preds)), 2),
            "min_ug_m3": round(float(np.min(preds)), 2),
            "max_ug_m3": round(float(np.max(preds)), 2),
            "p90_ug_m3": round(float(np.percentile(preds, 90)), 2),
            "mean_uncertainty_ug_m3": round(float(np.mean(uncertainty)), 2),
            "scientific_notice": (
                "Downscaled grid values are AI-estimated ground-level concentrations (µg/m³), "
                "not native fine-resolution satellite observations."
            ),
        },
    }
