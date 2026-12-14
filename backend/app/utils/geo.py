import json
from typing import Any

from shapely import wkt
from shapely.geometry import Point, Polygon, mapping, shape


def wkt_to_geojson(wkt_str: str | None) -> dict[str, Any] | None:
    if not wkt_str:
        return None
    cleaned = wkt_str.split(";", 1)[-1] if wkt_str.startswith("SRID=") else wkt_str
    geom = wkt.loads(cleaned)
    return mapping(geom)


def geojson_to_wkt(geojson: dict[str, Any]) -> str:
    geom = shape(geojson)
    return geom.wkt


def point_to_wkt(lon: float, lat: float) -> str:
    return Point(lon, lat).wkt


def bbox_to_polygon_wkt(min_lon: float, min_lat: float, max_lon: float, max_lat: float) -> str:
    poly = Polygon(
        [
            (min_lon, min_lat),
            (max_lon, min_lat),
            (max_lon, max_lat),
            (min_lon, max_lat),
            (min_lon, min_lat),
        ]
    )
    return poly.wkt


def wkt_point_coords(wkt_str: str | None) -> tuple[float, float] | None:
    if not wkt_str:
        return None
    cleaned = wkt_str.split(";", 1)[-1] if wkt_str.startswith("SRID=") else wkt_str
    geom = wkt.loads(cleaned)
    centroid = geom.centroid
    return (float(centroid.x), float(centroid.y))


def wkt_bounds(wkt_str: str | None) -> tuple[float, float, float, float] | None:
    if not wkt_str:
        return None
    cleaned = wkt_str.split(";", 1)[-1] if wkt_str.startswith("SRID=") else wkt_str
    geom = wkt.loads(cleaned)
    b = geom.bounds
    return (float(b[0]), float(b[1]), float(b[2]), float(b[3]))
