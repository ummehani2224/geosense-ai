from fastapi.testclient import TestClient


def test_cities_stations_and_summary(client: TestClient) -> None:
    cities_resp = client.get("/api/v1/cities")
    assert cities_resp.status_code == 200
    cities = cities_resp.json()
    assert len(cities) >= 2
    delhi = next(c for c in cities if "Delhi" in c["name"])

    stations_resp = client.get(f"/api/v1/stations?city_id={delhi['id']}")
    assert stations_resp.status_code == 200
    assert len(stations_resp.json()) >= 8

    search = client.get("/api/v1/locations/search?q=Anand")
    assert search.status_code == 200
    assert any("Anand Vihar" in item["name"] for item in search.json())

    summary = client.get(f"/api/v1/air-quality/summary?city_id={delhi['id']}&pollutant=NO2")
    assert summary.status_code == 200
    s_data = summary.json()
    assert s_data["is_demonstration_data"] is True
    assert s_data["observed_mean_ug_m3"] is not None
    assert s_data["monitoring_station_count"] >= 8

    history = client.get(f"/api/v1/air-quality/history?city_id={delhi['id']}&pollutant=NO2")
    assert history.status_code == 200
    assert len(history.json()["points"]) > 10

    sat = client.get(f"/api/v1/satellite/assets?city_id={delhi['id']}")
    assert sat.status_code == 200
    assert len(sat.json()) >= 1


def test_cpcb_csv_import_validation_and_dedup(
    client: TestClient, auth_headers: dict[str, dict[str, str]]
) -> None:
    cities = client.get("/api/v1/cities").json()
    delhi_id = next(c["id"] for c in cities if "Delhi" in c["name"])

    csv_payload = (
        "station_id,station_name,latitude,longitude,pollutant,measurement_timestamp,concentration,unit,quality_status,data_source\n"
        "CPCB-DL-01,Mandir Marg CPCB,28.6364,77.2011,NO2,2026-11-10T06:00:00Z,54.2,ug/m3,valid,CPCB Export\n"
        "CPCB-DL-01,Mandir Marg CPCB,28.6364,77.2011,NO2,2026-11-10T06:00:00Z,54.2,ug/m3,valid,CPCB Export\n"
        "CPCB-DL-01,Mandir Marg CPCB,28.6364,77.2011,NO2,2026-11-10T12:00:00Z,25.0,ppb,valid,CPCB Export\n"
        "CPCB-BAD,Invalid Row,999.0,77.20,NO2,2026-11-10T12:00:00Z,-5.0,ug/m3,valid,CPCB Export\n"
    ).encode("utf-8")

    resp = client.post(
        "/api/v1/ingestion/cpcb/upload",
        data={"city_id": str(delhi_id)},
        files={"file": ("cpcb_export.csv", csv_payload, "text/csv")},
        headers=auth_headers["researcher"],
    )
    assert resp.status_code == 200, resp.text
    result = resp.json()
    assert result["inserted_stations"] == 1
    assert result["inserted_observations"] == 2
    assert result["skipped_duplicates"] == 1
    assert result["rejected_count"] == 1

    # Invalid file extension must be rejected
    bad_ext = client.post(
        "/api/v1/ingestion/cpcb/upload",
        data={"city_id": str(delhi_id)},
        files={"file": ("malware.exe", b"MZ", "application/octet-stream")},
        headers=auth_headers["researcher"],
    )
    assert bad_ext.status_code == 400
