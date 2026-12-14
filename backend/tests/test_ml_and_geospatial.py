from pathlib import Path

from fastapi.testclient import TestClient
import numpy as np
import pandas as pd
import pytest

from app.geospatial.grid import generate_metric_grid
from app.geospatial.rasters import render_xyz_tile, sample_raster_lonlat, write_geotiff
from app.ml.downscaling import InsufficientTrainingDataError, train_and_evaluate_downscaling_suite


def test_geospatial_grid_and_geotiff_tiles(tmp_path: Path) -> None:
    bbox = (76.84, 28.40, 77.52, 28.88)
    grid = generate_metric_grid(bbox, resolution_m=1500, max_cells=1000)
    assert grid["epsg"] == 32643
    assert grid["width"] >= 4 and grid["height"] >= 4

    arr = np.full((grid["height"], grid["width"]), 48.5, dtype=np.float32)
    tif_path = write_geotiff(tmp_path / "test_no2.tif", arr, bbox)
    assert tif_path.exists()

    sampled = sample_raster_lonlat(tif_path, 77.2090, 28.6139)
    assert sampled == pytest.approx(48.5, abs=0.1)

    png_bytes = render_xyz_tile(tif_path, z=10, x=731, y=427)
    assert png_bytes.startswith(b"\x89PNG")


def test_training_refuses_insufficient_data() -> None:
    tiny_df = pd.DataFrame({"station_id": [1, 1], "observed_at": ["2026-11-01", "2026-11-02"]})
    with pytest.raises(InsufficientTrainingDataError):
        train_and_evaluate_downscaling_suite(tiny_df, {"city_name": "Empty"})


def test_end_to_end_training_downscaling_forecast_hotspots_reports_alerts_copilot(
    client: TestClient, auth_headers: dict[str, dict[str, str]]
) -> None:
    cities = client.get("/api/v1/cities").json()
    delhi_id = next(c["id"] for c in cities if "Delhi" in c["name"])

    # 1. Train models (baselines + RF + XGBoost + LightGBM + Forecaster)
    tr = client.post(
        "/api/v1/training/jobs",
        json={
            "city_id": delhi_id,
            "pollutant": "NO2",
            "model_types": ["climatology_baseline", "satellite_only_linear", "random_forest", "xgboost", "lightgbm"],
            "include_forecasting": True,
        },
        headers=auth_headers["researcher"],
    )
    assert tr.status_code == 202, tr.text
    tr_job = client.get(f"/api/v1/jobs/{tr.json()['id']}").json()
    assert tr_job["status"] == "completed", tr_job

    models = client.get("/api/v1/models").json()
    assert len(models) >= 5
    xgb_model = next(m for m in models if m["model_type"] == "xgboost")
    assert "mae" in xgb_model["evaluation_metrics"]
    assert "spatial_validation" in xgb_model["evaluation_metrics"]

    expl = client.get(f"/api/v1/models/{xgb_model['id']}/explanations")
    assert expl.status_code == 200
    assert len(expl.json()["global_feature_importance"]) > 0

    # 2. Run 500m downscaling inference job
    ds = client.post(
        "/api/v1/downscaling/jobs",
        json={"city_id": delhi_id, "pollutant": "NO2", "model_id": xgb_model["id"], "grid_resolution": 500},
        headers=auth_headers["researcher"],
    )
    assert ds.status_code == 202, ds.text
    ds_job = client.get(f"/api/v1/jobs/{ds.json()['id']}").json()
    assert ds_job["status"] == "completed", ds_job
    pred_id = ds_job["parameters"]["prediction_id"]

    # 3. Sample prediction & fetch raster tile PNG
    sample = client.get(f"/api/v1/predictions/{pred_id}/sample?lon=77.2090&lat=28.6139")
    assert sample.status_code == 200
    assert sample.json()["status"] == "estimated"
    assert sample.json()["estimated_no2_ug_m3"] > 0

    tile = client.get(f"/api/v1/predictions/{pred_id}/tiles/10/731/427")
    assert tile.status_code == 200
    assert tile.headers["content-type"] == "image/png"
    assert tile.content.startswith(b"\x89PNG")

    # 4. Verify forecasts & hotspots endpoints
    fcst = client.get(f"/api/v1/forecasts?city_id={delhi_id}&pollutant=NO2")
    assert fcst.status_code == 200
    assert fcst.json()["status"] == "available"
    assert "24h" in fcst.json()["horizons"]

    hotspots = client.get(f"/api/v1/hotspots?city_id={delhi_id}")
    assert hotspots.status_code == 200

    # 5. Alerts CRUD + evaluation
    al = client.post(
        "/api/v1/alerts",
        json={"city_id": delhi_id, "pollutant": "NO2", "threshold": 40.0, "enabled": True},
        headers=auth_headers["researcher"],
    )
    assert al.status_code == 201
    alert_id = al.json()["id"]

    ev = client.post("/api/v1/alerts/evaluate", headers=auth_headers["researcher"])
    assert ev.status_code == 200
    assert ev.json()["triggered"] >= 1

    patch_al = client.patch(
        f"/api/v1/alerts/{alert_id}", json={"threshold": 55.0}, headers=auth_headers["researcher"]
    )
    assert patch_al.status_code == 200
    assert patch_al.json()["threshold"] == 55.0

    # 6. Reports (PDF, CSV, GeoJSON, GeoTIFF) creation & download
    for rtype, expected_ct in [
        ("daily_pdf", "application/pdf"),
        ("csv_export", "text/csv"),
        ("geojson_export", "application/geo+json"),
        ("geotiff_export", "image/tiff"),
    ]:
        rep = client.post(
            "/api/v1/reports",
            json={"city_id": delhi_id, "report_type": rtype, "pollutant": "NO2"},
            headers=auth_headers["researcher"],
        )
        assert rep.status_code == 201, rep.text
        dl = client.get(rep.json()["download_url"], headers=auth_headers["researcher"])
        assert dl.status_code == 200
        assert expected_ct in dl.headers["content-type"]
        assert len(dl.content) > 50

    # 7. GeoSense Copilot disabled gracefully without GROQ_API_KEY
    chat = client.post(
        "/api/v1/assistant/chat",
        json={"message": "Summarize NO2 in Delhi NCR", "city_id": delhi_id},
        headers=auth_headers["researcher"],
    )
    assert chat.status_code == 200
    assert chat.json()["status"] == "not_configured"
    assert len(chat.json()["citations"]) >= 1
