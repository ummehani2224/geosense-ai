from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.cache import cache_service
from app.core.database import get_db
from app.models import City, User, UserRole
from app.repositories.geo_repo import GeoRepository
from app.schemas.geo import CityCreateRequest, CityResponse, LocationSearchItem, StationResponse
from app.utils.geo import bbox_to_polygon_wkt, point_to_wkt

router = APIRouter(tags=["Geographical Data"])


@router.get("/cities", response_model=list[CityResponse])
def list_cities(db: Session = Depends(get_db)) -> list[CityResponse]:
    key = cache_service.build_key("cities_list")
    cached = cache_service.get_json(key)
    if cached is not None:
        return [CityResponse(**c) for c in cached]
    data = GeoRepository(db).list_cities()
    cache_service.set_json(key, data, ttl_seconds=120)
    return [CityResponse(**c) for c in data]


@router.post("/cities", response_model=CityResponse, status_code=status.HTTP_201_CREATED)
def create_city(
    payload: CityCreateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.ADMIN, UserRole.RESEARCHER)),
) -> CityResponse:
    bbox = payload.bbox or (
        payload.center_lon - 0.18,
        payload.center_lat - 0.15,
        payload.center_lon + 0.18,
        payload.center_lat + 0.15,
    )
    city = City(
        name=payload.name.strip(),
        state=payload.state.strip(),
        country=payload.country.strip(),
        timezone=payload.timezone.strip(),
        center_geometry=point_to_wkt(payload.center_lon, payload.center_lat),
        boundary_geometry=bbox_to_polygon_wkt(*bbox),
    )
    db.add(city)
    db.commit()
    db.refresh(city)
    cache_service.invalidate_prefix("cities")
    data = GeoRepository(db).get_city(city.id)
    assert data is not None
    return CityResponse(**data)


@router.get("/cities/{city_id}", response_model=CityResponse)
def get_city(city_id: int, db: Session = Depends(get_db)) -> CityResponse:
    data = GeoRepository(db).get_city(city_id)
    if not data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="City not found.")
    return CityResponse(**data)


@router.get("/stations", response_model=list[StationResponse])
def list_stations(
    city_id: int | None = Query(default=None),
    pollutant: str = Query(default="NO2"),
    db: Session = Depends(get_db),
) -> list[StationResponse]:
    data = GeoRepository(db).list_stations(city_id=city_id, pollutant=pollutant.upper())
    return [StationResponse(**s) for s in data]


@router.get("/stations/{station_id}", response_model=StationResponse)
def get_station(station_id: int, db: Session = Depends(get_db)) -> StationResponse:
    data = GeoRepository(db).get_station(station_id)
    if not data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Monitoring station not found.")
    return StationResponse(**data)


@router.get("/locations/search", response_model=list[LocationSearchItem])
def search_locations(
    q: str = Query(min_length=1, max_length=120),
    limit: int = Query(default=15, ge=1, le=50),
    db: Session = Depends(get_db),
) -> list[LocationSearchItem]:
    data = GeoRepository(db).search_locations(q=q, limit=limit)
    return [LocationSearchItem(**item) for item in data]
