from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline

from app.core.config import get_settings
from app.ml.downscaling import InsufficientTrainingDataError, RANDOM_SEED, compute_regression_metrics

FORECAST_HORIZONS = [24, 48, 72]


def _build_supervised_forecast_frame(
    series_df: pd.DataFrame,
    horizon_hours: int,
) -> tuple[pd.DataFrame, pd.Series, pd.Series]:
    """Build strictly causal lag/rolling features + forecast weather for target at t + horizon_hours."""
    df = series_df.sort_values("observed_at").reset_index(drop=True).copy()
    step = max(1, int(round(horizon_hours / max(1.0, df["step_hours"].median()))))

    df["lag_1"] = df["concentration"].shift(1)
    df["lag_2"] = df["concentration"].shift(2)
    df["lag_4"] = df["concentration"].shift(4)
    df["roll_mean_4"] = df["concentration"].rolling(4, min_periods=1).mean()
    df["roll_std_4"] = df["concentration"].rolling(4, min_periods=1).std().fillna(0.0)
    df["hour"] = pd.to_datetime(df["observed_at"]).dt.hour
    df["hour_sin"] = np.sin(2.0 * np.pi * df["hour"] / 24.0)
    df["hour_cos"] = np.cos(2.0 * np.pi * df["hour"] / 24.0)

    # Target at t + horizon (strictly future relative to lag features)
    df["target"] = df["concentration"].shift(-step)
    df["persistence_baseline"] = df["concentration"]
    # Forecast weather covariates aligned to target validity time
    df["fcst_temp"] = df["temperature"].shift(-step)
    df["fcst_humidity"] = df["humidity"].shift(-step)
    df["fcst_wind_speed"] = df["wind_speed"].shift(-step)
    df["fcst_blh"] = df["boundary_layer_height"].shift(-step)

    feature_cols = [
        "concentration",
        "lag_1",
        "lag_2",
        "lag_4",
        "roll_mean_4",
        "roll_std_4",
        "hour_sin",
        "hour_cos",
        "fcst_temp",
        "fcst_humidity",
        "fcst_wind_speed",
        "fcst_blh",
    ]
    valid = df.dropna(subset=["target", "lag_1"]).reset_index(drop=True)
    return valid[feature_cols], valid["target"], valid["persistence_baseline"]


def train_forecast_models(
    city_series_df: pd.DataFrame,
    city_name: str,
    version_tag: str | None = None,
    artifact_dir: Path | None = None,
) -> dict[str, Any]:
    """Train and evaluate separate 24h, 48h, and 72h LightGBM forecasting models vs persistence baseline."""
    if len(city_series_df) < 20:
        raise InsufficientTrainingDataError(
            f"Insufficient temporal observations ({len(city_series_df)}) to train 24h/48h/72h forecast models. Need >= 20 time steps."
        )

    df = city_series_df.sort_values("observed_at").reset_index(drop=True).copy()
    diffs = pd.to_datetime(df["observed_at"]).diff().dt.total_seconds().dropna() / 3600.0
    df["step_hours"] = float(diffs.median()) if len(diffs) > 0 and diffs.median() > 0 else 6.0

    version = version_tag or datetime.now(timezone.utc).strftime("fcst_%Y%m%d_%H%M%S")
    out_dir = (artifact_dir or get_settings().artifact_root) / version
    out_dir.mkdir(parents=True, exist_ok=True)

    horizon_models: dict[str, Any] = {}
    horizon_metrics: dict[str, Any] = {}
    residual_stds: dict[str, float] = {}

    for h in FORECAST_HORIZONS:
        X, y, persistence = _build_supervised_forecast_frame(df, horizon_hours=h)
        if len(X) < 10:
            continue
        split = max(int(len(X) * 0.75), 6)
        if split >= len(X):
            split = len(X) - 2
        X_tr, X_te = X.iloc[:split], X.iloc[split:]
        y_tr, y_te = y.iloc[:split].to_numpy(), y.iloc[split:].to_numpy()
        pers_te = persistence.iloc[split:].to_numpy()

        pipe = Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                (
                    "reg",
                    LGBMRegressor(
                        n_estimators=120,
                        max_depth=5,
                        learning_rate=0.06,
                        num_leaves=16,
                        random_state=RANDOM_SEED,
                        verbose=-1,
                    ),
                ),
            ]
        )
        pipe.fit(X_tr, y_tr)
        preds_te = pipe.predict(X_te)

        model_m = compute_regression_metrics(y_te, preds_te)
        pers_m = compute_regression_metrics(y_te, pers_te)
        res_std = float(np.std(y_te - preds_te)) if len(y_te) > 1 else 6.0

        # Refit on all available causal rows for operational forecasting
        full_pipe = Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                (
                    "reg",
                    LGBMRegressor(
                        n_estimators=120,
                        max_depth=5,
                        learning_rate=0.06,
                        num_leaves=16,
                        random_state=RANDOM_SEED,
                        verbose=-1,
                    ),
                ),
            ]
        )
        full_pipe.fit(X, y)

        key = f"{h}h"
        horizon_models[key] = full_pipe
        residual_stds[key] = round(max(res_std, 2.0), 3)
        horizon_metrics[key] = {
            "horizon_hours": h,
            "model_metrics": model_m,
            "persistence_baseline_metrics": pers_m,
            "residual_std_ug_m3": residual_stds[key],
            "validation_samples": int(len(y_te)),
        }

    if not horizon_models:
        raise InsufficientTrainingDataError("Time series span is too short to support 24h/48h/72h horizons.")

    artifact_path = out_dir / "lightgbm_forecaster.joblib"
    joblib.dump(
        {
            "models": horizon_models,
            "residual_stds": residual_stds,
            "version": version,
            "trained_at": datetime.now(timezone.utc).isoformat(),
        },
        artifact_path,
    )

    metrics_payload = {
        "primary_unit": "ug/m3",
        "horizons": horizon_metrics,
        "mae": round(float(np.mean([v["model_metrics"]["mae"] for v in horizon_metrics.values()])), 4),
        "rmse": round(float(np.mean([v["model_metrics"]["rmse"] for v in horizon_metrics.values()])), 4),
        "r2": round(float(np.mean([v["model_metrics"]["r2"] for v in horizon_metrics.values()])), 4),
        "mbe": round(float(np.mean([v["model_metrics"]["mbe"] for v in horizon_metrics.values()])), 4),
        "validation_method": "Chronological Time-Based Split (strictly causal lag + forecast weather)",
    }
    (out_dir / "forecast_metrics.json").write_text(json.dumps(metrics_payload, indent=2), encoding="utf-8")

    return {
        "model_name": f"GeoSense NO2 Forecaster ({city_name})",
        "model_type": "forecast_lightgbm",
        "version": version,
        "artifact_uri": str(artifact_path),
        "dataset_version": f"{city_name}_ts_{len(df)}steps_{version}",
        "evaluation_metrics": metrics_payload,
        "feature_schema": {"horizons": list(horizon_models.keys()), "target": "future_surface_no2_ug_m3"},
    }


def generate_multi_horizon_forecast(
    artifact_uri: str,
    recent_series: list[dict[str, Any]],
    weather_forecasts: list[dict[str, Any]],
) -> dict[str, Any]:
    """Generate 24h, 48h, and 72h NO2 forecasts with 80% prediction intervals from a trained model."""
    bundle = joblib.load(artifact_uri)
    models: dict[str, Any] = bundle["models"]
    residual_stds: dict[str, float] = bundle["residual_stds"]

    ordered = sorted(recent_series, key=lambda r: r["observed_at"])
    concs = [float(r["concentration"]) for r in ordered]
    latest_ts: datetime = ordered[-1]["observed_at"]
    if latest_ts.tzinfo is None:
        latest_ts = latest_ts.replace(tzinfo=timezone.utc)

    c0 = concs[-1]
    lag1 = concs[-2] if len(concs) >= 2 else c0
    lag2 = concs[-3] if len(concs) >= 3 else lag1
    lag4 = concs[-5] if len(concs) >= 5 else lag2
    roll_mean = float(np.mean(concs[-4:]))
    roll_std = float(np.std(concs[-4:])) if len(concs) >= 2 else 0.0

    horizons_out: dict[str, Any] = {}
    points: list[dict[str, Any]] = []
    issued_at = datetime.now(timezone.utc)

    for h in FORECAST_HORIZONS:
        key = f"{h}h"
        if key not in models:
            continue
        valid_at = latest_ts + timedelta(hours=h)
        wf_vars: dict[str, Any] = {}
        if weather_forecasts:
            idx = min(h - 1, len(weather_forecasts) - 1)
            wf_vars = weather_forecasts[idx].get("forecast_variables", {})

        hour_rad = 2.0 * np.pi * valid_at.hour / 24.0
        X_row = pd.DataFrame(
            [
                {
                    "concentration": c0,
                    "lag_1": lag1,
                    "lag_2": lag2,
                    "lag_4": lag4,
                    "roll_mean_4": roll_mean,
                    "roll_std_4": roll_std,
                    "hour_sin": float(np.sin(hour_rad)),
                    "hour_cos": float(np.cos(hour_rad)),
                    "fcst_temp": float(wf_vars.get("temperature", 24.0)),
                    "fcst_humidity": float(wf_vars.get("humidity", 55.0)),
                    "fcst_wind_speed": float(wf_vars.get("wind_speed", 2.6)),
                    "fcst_blh": float(wf_vars.get("boundary_layer_height", 620.0)),
                }
            ]
        )
        pred = float(np.clip(models[key].predict(X_row)[0], 1.0, 500.0))
        half_width = 1.2816 * float(residual_stds.get(key, 6.0))
        entry = {
            "horizon": key,
            "horizon_hours": h,
            "valid_at": valid_at.isoformat(),
            "mean_ug_m3": round(pred, 2),
            "lower_80_ug_m3": round(max(1.0, pred - half_width), 2),
            "upper_80_ug_m3": round(pred + half_width, 2),
            "weather_context": wf_vars,
        }
        horizons_out[key] = entry
        points.append(entry)

    return {
        "issued_at": issued_at.isoformat(),
        "model_version": bundle.get("version"),
        "unit": "ug/m3",
        "horizons": horizons_out,
        "points": points,
    }
