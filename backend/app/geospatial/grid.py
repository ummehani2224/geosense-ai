import math
from typing import Any

import numpy as np
from pyproj import CRS, Transformer
from shapely.geometry import Point, Polygon, box


def utm_epsg_for_lonlat(lon: float, lat: float) -> int:
    """Select the appropriate WGS84 UTM EPSG code for metric distance/grid calculations."""
    zone = int(math.floor((lon + 180.0) / 6.0)) + 1
    return (32600 if lat >= 0 else 32700) + zone


def generate_metric_grid(
    bbox_wgs84: tuple[float, float, float, float],
    resolution_m: int = 500,
    max_cells: int = 25000,
) -> dict[str, Any]:
    """Generate a regular metric prediction grid in local UTM and return WGS84 cell centers + raster metadata."""
    min_lon, min_lat, max_lon, max_lat = bbox_wgs84
    center_lon = (min_lon + max_lon) / 2.0
    center_lat = (min_lat + max_lat) / 2.0
    epsg = utm_epsg_for_lonlat(center_lon, center_lat)

    crs_wgs84 = CRS.from_epsg(4326)
    crs_utm = CRS.from_epsg(epsg)
    to_utm = Transformer.from_crs(crs_wgs84, crs_utm, always_xy=True)
    to_wgs = Transformer.from_crs(crs_utm, crs_wgs84, always_xy=True)

    x_min, y_min = to_utm.transform(min_lon, min_lat)
    x_max, y_max = to_utm.transform(max_lon, max_lat)

    width = max(4, int(math.ceil((x_max - x_min) / resolution_m)))
    height = max(4, int(math.ceil((y_max - y_min) / resolution_m)))

    effective_resolution_m = float(resolution_m)
    if width * height > max_cells:
        scale = math.sqrt((width * height) / max_cells)
        width = max(4, int(width / scale))
        height = max(4, int(height / scale))
        effective_resolution_m = round(resolution_m * scale, 1)

    xs = np.linspace(x_min + effective_resolution_m / 2.0, x_max - effective_resolution_m / 2.0, width)
    ys = np.linspace(y_max - effective_resolution_m / 2.0, y_min + effective_resolution_m / 2.0, height)
    xx, yy = np.meshgrid(xs, ys)
    lons, lats = to_wgs.transform(xx.ravel(), yy.ravel())

    return {
        "epsg": epsg,
        "requested_resolution_m": resolution_m,
        "effective_resolution_m": effective_resolution_m,
        "width": width,
        "height": height,
        "utm_bounds": (float(x_min), float(y_min), float(x_max), float(y_max)),
        "wgs84_bounds": bbox_wgs84,
        "lons": np.asarray(lons, dtype=np.float64),
        "lats": np.asarray(lats, dtype=np.float64),
    }


def polygon_area_km2(polygon: Polygon) -> float:
    """Compute geodesic/metric area in km^2 using the local UTM projection."""
    c = polygon.centroid
    epsg = utm_epsg_for_lonlat(c.x, c.y)
    to_utm = Transformer.from_crs(CRS.from_epsg(4326), CRS.from_epsg(epsg), always_xy=True)
    coords = [to_utm.transform(x, y) for x, y in polygon.exterior.coords]
    return round(Polygon(coords).area / 1_000_000.0, 3)


def haversine_km(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    r = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2.0) ** 2
    )
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))
