"""Tests for official CPCB Indian AQI engine, zero-leakage causal framing, and 10-day forecasting APIs."""

from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
import numpy as np
import pandas as pd

from app.ml.aqi import calculate_indian_aqi, compute_pollutant_sub_index
from app.ml.forecast_10day import build_causal_horizon_dataset


def test_cpcb_aqi_breakpoints_and_categories() -> None:
    # Exact boundary checks per official CPCB NAQI (2014) table
    assert compute_pollutant_sub_index("PM2.5", 30.0)["sub_index"] == 50.0
    assert compute_pollutant_sub_index("PM2.5", 60.0)["sub_index"] == 100.0
    assert compute_pollutant_sub_index("PM2.5", 90.0)["sub_index"] == 200.0
    assert compute_pollutant_sub_index("PM2.5", 120.0)["sub_index"] == 300.0
    assert compute_pollutant_sub_index("PM2.5", 250.0)["sub_index"] == 400.0
    assert compute_pollutant_sub_index("NO2", 40.0)["sub_index"] == 50.0
    assert compute_pollutant_sub_index("NO2", 80.0)["sub_index"] == 100.0

    # Unit normalization consistency (CO in ug/m3 vs mg/m3)
    co_mg = compute_pollutant_sub_index("CO", 2.0, unit="mg/m3")["sub_index"]
    co_ug = compute_pollutant_sub_index("CO", 2000.0, unit="ug/m3")["sub_index"]
    assert abs(co_mg - co_ug) < 0.01

    # Valid multi-pollutant overall AQI (>=3 pollutants including PM2.5 or PM10)
    res = calculate_indian_aqi({"PM2.5": 110.0, "PM10": 180.0, "NO2": 65.0})
    assert res.aqi_available is True
    assert res.dominant_pollutant == "PM2.5"
    assert res.category == "Poor"
    assert 201.0 <= (res.overall_aqi or 0) <= 300.0


def test_cpcb_aqi_refuses_no2_alone_or_missing_pm() -> None:
    # NEVER calculate overall AQI from NO2 alone
    only_no2 = calculate_indian_aqi({"NO2": 95.0})
    assert only_no2.aqi_available is False
    assert only_no2.overall_aqi is None
    assert only_no2.insufficiency_reason is not None
    assert "NO2" in only_no2.sub_indices

    # 3 gaseous pollutants without PM2.5 or PM10 must still refuse overall AQI
    no_pm = calculate_indian_aqi({"NO2": 70.0, "SO2": 35.0, "O3": 90.0})
    assert no_pm.aqi_available is False
    assert no_pm.overall_aqi is None
    assert "PM2.5" in (no_pm.insufficiency_reason or "")


def test_causal_horizon_dataset_prevents_temporal_leakage() -> None:
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    n = 30
    df = pd.DataFrame(
        {
            "date": [base + timedelta(days=i) for i in range(n)],
            "concentration": [float(10 + i) for i in range(n)],
            "temperature": [20.0 + i * 0.1 for i in range(n)],
            "humidity": [55.0] * n,
            "wind_speed": [2.5] * n,
            "wind_direction": [270.0] * n,
            "precipitation": [0.0] * n,
            "pressure": [1013.0] * n,
            "boundary_layer_height": [600.0] * n,
            "sat_no2_mol_m2": [1.2e-4] * n,
            "city_lat": [28.6] * n,
            "city_lon": [77.2] * n,
            "mean_elevation_m": [215.0] * n,
            "mean_ndvi": [0.22] * n,
            "mean_road_density": [8.5] * n,
            "mean_built_up": [0.75] * n,
        }
    )
    X, y, persistence, _ = build_causal_horizon_dataset(df, horizon_days=3)
    # Row 0 corresponds to t=1 (conc=11), lag_1d=10, and target must be t+3 = conc at t=4 (=14)
    assert X.iloc[0]["conc_t0"] == 11.0
    assert X.iloc[0]["lag_1d"] == 10.0
    assert y.iloc[0] == 14.0
    assert persistence.iloc[0] == 11.0
    # Ensure NO lag feature exceeds conc_t0 (monotonically increasing series guarantees zero future target leakage)
    assert (X["lag_1d"] < X["conc_t0"]).all()
    assert (X["conc_t0"] < y).all()


def test_10day_forecast_training_and_endpoints(
    client: TestClient, auth_headers: dict[str, dict[str, str]]
) -> None:
    cities = client.get("/api/v1/cities").json()
    delhi_id = next(c["id"] for c in cities if "Delhi" in c["name"])

    # Viewer cannot trigger training
    unauth = client.post(
        "/api/v1/forecasts/train",
        json={"city_id": delhi_id, "run_sync": True},
        headers=auth_headers["viewer"],
    )
    assert unauth.status_code == 403

    # Train 10-day forecasting suite synchronously for Delhi NCR
    train_resp = client.post(
        "/api/v1/forecasts/train",
        json={"city_id": delhi_id, "pollutants": ["NO2", "PM2.5", "PM10"], "run_sync": True},
        headers=auth_headers["researcher"],
    )
    assert train_resp.status_code == 202, train_resp.text
    t_body = train_resp.json()
    assert set(t_body["trained_pollutants"]) >= {"NO2", "PM2.5", "PM10"}

    # Fetch 10-day forecast
    fcst_resp = client.get(f"/api/v1/forecasts/10-day?city_id={delhi_id}&pollutant=NO2&horizon=10d")
    assert fcst_resp.status_code == 200, fcst_resp.text
    f_data = fcst_resp.json()
    assert f_data["status"] == "available"
    assert f_data["issued_at"] is not None
    assert f_data["aqi_supported"] is True
    assert len(f_data["daily_forecasts"]) == 10

    # Verify interval validity and non-decreasing uncertainty width over horizon
    widths = []
    for day in f_data["daily_forecasts"]:
        assert day["lower_bound"] <= day["predicted_concentration"] <= day["upper_bound"]
        assert day["aqi"] is not None
        assert day["aqi_category"] in {"Good", "Satisfactory", "Moderate", "Poor", "Very Poor", "Severe"}
        widths.append(day["upper_bound"] - day["lower_bound"])
    assert widths[-1] >= widths[0]

    # Horizon filter works (3d -> 3 daily forecasts)
    fcst_3d = client.get(f"/api/v1/forecasts/10-day?city_id={delhi_id}&pollutant=NO2&horizon=3d")
    assert fcst_3d.status_code == 200
    assert len(fcst_3d.json()["daily_forecasts"]) == 3

    # Metrics endpoint compares persistence, random_forest, xgboost, lightgbm
    metrics_resp = client.get(f"/api/v1/forecasts/metrics?city_id={delhi_id}&pollutant=NO2")
    assert metrics_resp.status_code == 200
    m_data = metrics_resp.json()
    model_types = {m["model_type"] for m in m_data["by_model"]}
    assert {"persistence", "random_forest", "xgboost", "lightgbm"}.issubset(model_types)

    # Models endpoint lists trained 10-day forecasters
    models_resp = client.get(f"/api/v1/forecasts/models?city_id={delhi_id}")
    assert models_resp.status_code == 200
    assert models_resp.json()["total"] >= 3
