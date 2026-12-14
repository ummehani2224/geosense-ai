from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    City,
    DataSource,
    Hotspot,
    MLModel,
    Observation,
    Prediction,
    SatelliteAsset,
    Station,
    WeatherForecast,
    WeatherObservation,
)
from app.utils.geo import wkt_bounds, wkt_point_coords, wkt_to_geojson


class GeoRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_cities(self) -> list[dict[str, Any]]:
        cities = self.db.scalars(select(City).order_by(City.id.asc())).all()
        counts = dict(
            self.db.execute(
                select(Station.city_id, func.count(Station.id)).group_by(Station.city_id)
            ).all()
        )
        results: list[dict[str, Any]] = []
        for city in cities:
            bounds = wkt_bounds(city.boundary_geometry)
            results.append(
                {
                    "id": city.id,
                    "name": city.name,
                    "state": city.state,
                    "country": city.country,
                    "timezone": city.timezone,
                    "center": wkt_to_geojson(city.center_geometry),
                    "boundary": wkt_to_geojson(city.boundary_geometry),
                    "bounds": list(bounds) if bounds else None,
                    "station_count": int(counts.get(city.id, 0)),
                    "is_primary_region": "delhi" in city.name.lower(),
                }
            )
        return results

    def get_city(self, city_id: int) -> dict[str, Any] | None:
        city = self.db.get(City, city_id)
        if not city:
            return None
        station_count = self.db.scalar(select(func.count(Station.id)).where(Station.city_id == city.id)) or 0
        bounds = wkt_bounds(city.boundary_geometry)
        return {
            "id": city.id,
            "name": city.name,
            "state": city.state,
            "country": city.country,
            "timezone": city.timezone,
            "center": wkt_to_geojson(city.center_geometry),
            "boundary": wkt_to_geojson(city.boundary_geometry),
            "bounds": list(bounds) if bounds else None,
            "station_count": int(station_count),
            "is_primary_region": "delhi" in city.name.lower(),
        }

    def list_stations(self, city_id: int | None = None, pollutant: str = "NO2") -> list[dict[str, Any]]:
        stmt = select(Station).order_by(Station.id.asc())
        if city_id is not None:
            stmt = stmt.where(Station.city_id == city_id)
        stations = self.db.scalars(stmt).all()

        results: list[dict[str, Any]] = []
        for st in stations:
            coords = wkt_point_coords(st.location_geometry)
            latest_obs = self.db.scalar(
                select(Observation)
                .where(Observation.station_id == st.id, Observation.pollutant == pollutant)
                .order_by(Observation.observed_at.desc())
                .limit(1)
            )
            results.append(
                {
                    "id": st.id,
                    "external_id": st.external_id,
                    "city_id": st.city_id,
                    "name": st.name,
                    "provider": st.provider,
                    "longitude": coords[0] if coords else None,
                    "latitude": coords[1] if coords else None,
                    "geometry": wkt_to_geojson(st.location_geometry),
                    "metadata": st.station_metadata,
                    "is_active": st.is_active,
                    "latest_no2_ug_m3": round(latest_obs.concentration, 2) if latest_obs else None,
                    "latest_observed_at": latest_obs.observed_at if latest_obs else None,
                }
            )
        return results

    def get_station(self, station_id: int) -> dict[str, Any] | None:
        st = self.db.get(Station, station_id)
        if not st:
            return None
        coords = wkt_point_coords(st.location_geometry)
        latest_obs = self.db.scalar(
            select(Observation)
            .where(Observation.station_id == st.id)
            .order_by(Observation.observed_at.desc())
            .limit(1)
        )
        return {
            "id": st.id,
            "external_id": st.external_id,
            "city_id": st.city_id,
            "name": st.name,
            "provider": st.provider,
            "longitude": coords[0] if coords else None,
            "latitude": coords[1] if coords else None,
            "geometry": wkt_to_geojson(st.location_geometry),
            "metadata": st.station_metadata,
            "is_active": st.is_active,
            "latest_no2_ug_m3": round(latest_obs.concentration, 2) if latest_obs else None,
            "latest_observed_at": latest_obs.observed_at if latest_obs else None,
        }

    def search_locations(self, q: str, limit: int = 15) -> list[dict[str, Any]]:
        pattern = f"%{q.strip()}%"
        results: list[dict[str, Any]] = []
        cities = self.db.scalars(
            select(City).where(City.name.ilike(pattern) | City.state.ilike(pattern)).limit(limit)
        ).all()
        for c in cities:
            coords = wkt_point_coords(c.center_geometry)
            results.append(
                {
                    "entity_type": "city",
                    "id": c.id,
                    "name": c.name,
                    "subtitle": f"{c.state}, {c.country}",
                    "longitude": coords[0] if coords else None,
                    "latitude": coords[1] if coords else None,
                    "city_id": c.id,
                }
            )
        stations = self.db.scalars(
            select(Station).where(Station.name.ilike(pattern) | Station.external_id.ilike(pattern)).limit(limit)
        ).all()
        for s in stations:
            coords = wkt_point_coords(s.location_geometry)
            results.append(
                {
                    "entity_type": "station",
                    "id": s.id,
                    "name": s.name,
                    "subtitle": f"Station ({s.provider}) · {s.external_id}",
                    "longitude": coords[0] if coords else None,
                    "latitude": coords[1] if coords else None,
                    "city_id": s.city_id,
                }
            )
        return results[:limit]

    def get_observations(
        self,
        city_id: int | None = None,
        station_id: int | None = None,
        pollutant: str = "NO2",
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        stmt = (
            select(Observation, Station.name, DataSource.provider)
            .join(Station, Station.id == Observation.station_id)
            .outerjoin(DataSource, DataSource.id == Observation.source_id)
            .where(Observation.pollutant == pollutant)
        )
        if city_id is not None:
            stmt = stmt.where(Station.city_id == city_id)
        if station_id is not None:
            stmt = stmt.where(Observation.station_id == station_id)
        if start_time is not None:
            stmt = stmt.where(Observation.observed_at >= start_time)
        if end_time is not None:
            stmt = stmt.where(Observation.observed_at <= end_time)

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = self.db.execute(
            stmt.order_by(Observation.observed_at.desc()).offset(offset).limit(limit)
        ).all()

        items = [
            {
                "id": obs.id,
                "station_id": obs.station_id,
                "station_name": st_name,
                "pollutant": obs.pollutant,
                "concentration": round(obs.concentration, 3),
                "unit": obs.unit,
                "observed_at": obs.observed_at,
                "quality_flag": obs.quality_flag,
                "source_id": obs.source_id,
                "data_provenance": (
                    "demonstration_synthetic"
                    if (obs.quality_flag == "synthetic_demo" or (provider or "").lower() == "geosense_demo")
                    else "observed"
                ),
                "ingested_at": obs.ingested_at,
            }
            for obs, st_name, provider in rows
        ]
        return items, int(total)

    def get_latest_satellite_asset(self, city_id: int, pollutant: str = "NO2") -> SatelliteAsset | None:
        return self.db.scalar(
            select(SatelliteAsset)
            .where(SatelliteAsset.city_id == city_id, SatelliteAsset.pollutant == pollutant)
            .order_by(SatelliteAsset.observation_time.desc())
            .limit(1)
        )

    def get_latest_prediction(
        self, city_id: int, pollutant: str = "NO2", prediction_type: str = "downscaling"
    ) -> Prediction | None:
        return self.db.scalar(
            select(Prediction)
            .where(
                Prediction.city_id == city_id,
                Prediction.pollutant == pollutant,
                Prediction.prediction_type == prediction_type,
            )
            .order_by(Prediction.issued_at.desc())
            .limit(1)
        )

    def get_active_model(self, model_type_prefix: str | None = None) -> MLModel | None:
        stmt = select(MLModel).where(MLModel.status == "ready").order_by(MLModel.training_date.desc())
        if model_type_prefix:
            stmt = stmt.where(MLModel.model_type.ilike(f"%{model_type_prefix}%"))
        return self.db.scalar(stmt.limit(1))

    def count_hotspots(self, city_id: int) -> int:
        return int(self.db.scalar(select(func.count(Hotspot.id)).where(Hotspot.city_id == city_id)) or 0)

    def list_weather_observations(self, city_id: int, limit: int = 72) -> list[WeatherObservation]:
        return list(
            self.db.scalars(
                select(WeatherObservation)
                .where(WeatherObservation.city_id == city_id)
                .order_by(WeatherObservation.observed_at.desc())
                .limit(limit)
            ).all()
        )

    def list_weather_forecasts(self, city_id: int, limit: int = 72) -> list[WeatherForecast]:
        return list(
            self.db.scalars(
                select(WeatherForecast)
                .where(WeatherForecast.city_id == city_id)
                .order_by(WeatherForecast.valid_at.asc())
                .limit(limit)
            ).all()
        )
