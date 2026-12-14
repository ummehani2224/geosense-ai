import csv
from datetime import datetime, timezone
import io
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.cache import cache_service
from app.models import City, DataSource, Observation, Station
from app.utils.geo import point_to_wkt

REQUIRED_COLUMNS = {
    "station_id",
    "station_name",
    "latitude",
    "longitude",
    "pollutant",
    "measurement_timestamp",
    "concentration",
    "unit",
}

VALID_POLLUTANTS = {"NO2", "PM2.5", "PM10", "SO2", "O3", "CO"}
NO2_PPB_TO_UG_M3 = 1.88  # Standard 25C, 1 atm molecular weight conversion for NO2


def normalize_concentration(pollutant: str, value: float, unit: str) -> tuple[float, str]:
    u = unit.strip().lower().replace("µ", "u").replace("μ", "u")
    if u in {"ug/m3", "ug/m^3", "ug m-3"}:
        return value, "ug/m3"
    if u == "ppb" and pollutant.upper() == "NO2":
        return round(value * NO2_PPB_TO_UG_M3, 4), "ug/m3"
    if u == "mg/m3":
        return round(value * 1000.0, 4), "ug/m3"
    return value, unit.strip()


def import_cpcb_csv_bytes(
    db: Session,
    csv_bytes: bytes,
    city_id: int,
    default_source_name: str = "CPCB Ground Monitoring Import",
) -> dict[str, Any]:
    """Validate and persist an authorized manually exported CPCB historical CSV file."""
    city = db.get(City, city_id)
    if not city:
        raise ValueError(f"City id {city_id} does not exist.")

    text_stream = io.StringIO(csv_bytes.decode("utf-8-sig"))
    reader = csv.DictReader(text_stream)
    if not reader.fieldnames:
        raise ValueError("CSV file has no header row.")

    normalized_headers = {h.strip().lower() for h in reader.fieldnames if h}
    missing = REQUIRED_COLUMNS - normalized_headers
    if missing:
        raise ValueError(f"CSV missing required columns: {', '.join(sorted(missing))}")

    data_source = db.scalar(
        select(DataSource).where(
            DataSource.provider == "cpcb_csv",
            DataSource.dataset_name == default_source_name,
        )
    )
    if not data_source:
        data_source = DataSource(
            provider="cpcb_csv",
            dataset_name=default_source_name,
            license="CPCB India Public Environmental Data (user-imported CSV)",
            attribution="Central Pollution Control Board (CPCB), Ministry of Environment, Forest and Climate Change, India",
            status="available",
        )
        db.add(data_source)
        db.flush()

    inserted_stations = 0
    inserted_observations = 0
    skipped_duplicates = 0
    rejected_rows: list[dict[str, Any]] = []

    station_cache: dict[str, Station] = {}
    seen_keys: set[tuple[int, str, datetime]] = set()

    for row_idx, raw_row in enumerate(reader, start=2):
        row = {k.strip().lower(): (v.strip() if isinstance(v, str) else "") for k, v in raw_row.items() if k}
        try:
            ext_id = row["station_id"]
            st_name = row["station_name"]
            lat = float(row["latitude"])
            lon = float(row["longitude"])
            pollutant = row["pollutant"].upper()
            conc = float(row["concentration"])
            unit = row["unit"] or "ug/m3"
            quality_flag = row.get("quality_flag") or row.get("quality_status") or "valid"
            ts = datetime.fromisoformat(row["measurement_timestamp"].replace("Z", "+00:00"))
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)

            if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
                raise ValueError("Coordinates out of WGS84 bounds")
            if pollutant not in VALID_POLLUTANTS:
                raise ValueError(f"Unsupported pollutant '{pollutant}'")
            if conc < 0 or conc > 5000:
                raise ValueError(f"Concentration {conc} outside valid physical bounds [0, 5000]")

            norm_conc, norm_unit = normalize_concentration(pollutant, conc, unit)

            station = station_cache.get(ext_id)
            if station is None:
                station = db.scalar(
                    select(Station).where(Station.external_id == ext_id, Station.provider == "cpcb")
                )
                if station is None:
                    station = Station(
                        external_id=ext_id,
                        city_id=city_id,
                        name=st_name,
                        location_geometry=point_to_wkt(lon, lat),
                        provider="cpcb",
                        station_metadata={"data_source": row.get("data_source", "CPCB CSV Import")},
                        is_active=True,
                    )
                    db.add(station)
                    db.flush()
                    inserted_stations += 1
                station_cache[ext_id] = station

            dedup_key = (station.id, pollutant, ts)
            if dedup_key in seen_keys:
                skipped_duplicates += 1
                continue

            exists = db.scalar(
                select(Observation.id).where(
                    Observation.station_id == station.id,
                    Observation.pollutant == pollutant,
                    Observation.observed_at == ts,
                )
            )
            if exists is not None:
                seen_keys.add(dedup_key)
                skipped_duplicates += 1
                continue

            seen_keys.add(dedup_key)
            db.add(
                Observation(
                    station_id=station.id,
                    pollutant=pollutant,
                    concentration=norm_conc,
                    unit=norm_unit,
                    observed_at=ts,
                    quality_flag=quality_flag,
                    source_id=data_source.id,
                )
            )
            inserted_observations += 1
        except Exception as exc:
            rejected_rows.append({"row": row_idx, "error": str(exc)})

    data_source.last_successful_sync = datetime.now(timezone.utc)
    data_source.status = "available"
    db.commit()
    cache_service.invalidate_prefix("aq_summary")

    return {
        "status": "completed",
        "city_id": city_id,
        "inserted_stations": inserted_stations,
        "inserted_observations": inserted_observations,
        "skipped_duplicates": skipped_duplicates,
        "rejected_count": len(rejected_rows),
        "rejected_sample": rejected_rows[:10],
    }
