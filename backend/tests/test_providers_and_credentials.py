from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.integrations.cds_adapter import CopernicusCDSAdapter
from app.integrations.gee_adapter import GoogleEarthEngineAdapter
from app.integrations.open_meteo_adapter import OpenMeteoAdapter
from app.integrations.openaq_adapter import OpenAQAdapter
from app.integrations.osm_adapter import OpenStreetMapAdapter


def test_configuration_status_never_exposes_secrets(client: TestClient) -> None:
    resp = client.get("/api/v1/system/configuration-status")
    assert resp.status_code == 200
    body = resp.json()
    assert "services" in body
    assert body["services"]["google_earth_engine"]["status"] == "not_configured"
    assert body["services"]["openaq"]["status"] == "not_configured"
    assert body["services"]["geosense_copilot_groq"]["status"] == "not_configured"
    # Ensure no raw secret value is leaked anywhere in payload
    assert "pytest-secret-key" not in resp.text


def test_missing_credentials_graceful_adapters(tmp_path) -> None:
    bbox = (76.84, 28.40, 77.52, 28.88)
    gee_res = GoogleEarthEngineAdapter().fetch_sentinel5p_no2_stats(bbox, "2026-11-01", "2026-11-05")
    assert gee_res.status == "not_configured"

    openaq_res = OpenAQAdapter().discover_locations(bbox)
    assert openaq_res.status == "not_configured"

    cds_res = CopernicusCDSAdapter().download_era5_reanalysis(bbox, "2026", "11", ["01"], tmp_path / "era5.nc")
    assert cds_res.status == "not_configured"

    osm_res = OpenStreetMapAdapter().fetch_regional_geofeatures(bbox, allow_network=False)
    assert osm_res.status == "no_data"


def test_mocked_open_meteo_operational_forecast() -> None:
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "hourly": {
            "time": ["2026-12-09T12:00", "2026-12-09T13:00"],
            "temperature_2m": [21.5, 22.1],
            "relative_humidity_2m": [55.0, 52.0],
            "wind_speed_10m": [2.4, 2.8],
            "wind_direction_10m": [280.0, 285.0],
            "precipitation": [0.0, 0.0],
            "surface_pressure": [1014.0, 1013.8],
            "boundary_layer_height": [620.0, 680.0],
        }
    }
    mock_resp.raise_for_status.return_value = None

    adapter = OpenMeteoAdapter()
    with patch.object(adapter, "_request_with_retry", return_value=mock_resp):
        res = adapter.fetch_operational_forecast(28.6139, 77.2090, forecast_days=1)
    assert res.status == "available"
    assert len(res.records) == 2
    assert res.records[0]["data_stream"] == "operational_forecast"
    assert res.records[0]["forecast_variables"]["temperature"] == 21.5


def test_job_failure_handled_gracefully(client: TestClient, auth_headers: dict[str, dict[str, str]]) -> None:
    cities = client.get("/api/v1/cities").json()
    delhi_id = next(c["id"] for c in cities if "Delhi" in c["name"])

    # Triggering GEE ingestion without credentials must mark job failed (never hang)
    resp = client.post(
        "/api/v1/ingestion/jobs",
        json={"provider": "gee", "city_id": delhi_id},
        headers=auth_headers["researcher"],
    )
    assert resp.status_code == 202
    job_id = resp.json()["id"]

    job = client.get(f"/api/v1/jobs/{job_id}")
    assert job.status_code == 200
    assert job.json()["status"] == "failed"
    assert "not_configured" in (job.json()["error_message"] or "")
