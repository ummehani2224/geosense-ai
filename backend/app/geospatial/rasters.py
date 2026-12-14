import io
import math
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
import rasterio
from rasterio.crs import CRS
from rasterio.enums import Resampling
from rasterio.transform import from_bounds
from rasterio.warp import reproject, transform as warp_transform


# Accessible sequential color ramps (RGB tuples from low -> high)
PALETTES: dict[str, list[tuple[int, int, int]]] = {
    "no2": [
        (240, 249, 244),  # clean pale mint
        (166, 217, 193),  # soft sage teal
        (65, 171, 141),   # moderate teal-green
        (244, 196, 78),   # elevated amber
        (232, 118, 49),   # high burnt orange
        (185, 28, 28),    # severe crimson
    ],
    "satellite": [
        (241, 245, 249),
        (186, 230, 253),
        (56, 189, 248),
        (14, 116, 144),
        (30, 58, 138),
        (88, 28, 135),
    ],
    "uncertainty": [
        (247, 248, 245),
        (216, 226, 220),
        (148, 163, 184),
        (100, 116, 139),
        (51, 65, 85),
    ],
}


def write_geotiff(
    output_path: Path,
    grid_2d: np.ndarray,
    wgs84_bounds: tuple[float, float, float, float],
    nodata: float = -9999.0,
    tags: dict[str, Any] | None = None,
) -> Path:
    """Write a Cloud-Optimized-ready tiled GeoTIFF in EPSG:4326 with overviews."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    arr = np.asarray(grid_2d, dtype=np.float32)
    height, width = arr.shape
    min_lon, min_lat, max_lon, max_lat = wgs84_bounds
    transform = from_bounds(min_lon, min_lat, max_lon, max_lat, width, height)

    profile: dict[str, Any] = {
        "driver": "GTiff",
        "height": height,
        "width": width,
        "count": 1,
        "dtype": "float32",
        "crs": CRS.from_epsg(4326),
        "transform": transform,
        "nodata": nodata,
        "compress": "deflate",
    }
    if width >= 16 and height >= 16:
        profile.update({"tiled": True, "blockxsize": 16, "blockysize": 16})

    with rasterio.open(output_path, "w", **profile) as dst:
        dst.write(arr, 1)
        if tags:
            dst.update_tags(**{str(k): str(v) for k, v in tags.items()})
        if width >= 32 and height >= 32:
            dst.build_overviews([2, 4], Resampling.average)
            dst.update_tags(ns="rio_overview", resampling="average")
    return output_path


def sample_raster_lonlat(raster_path: Path, lon: float, lat: float) -> float | None:
    """Sample a single float value from a GeoTIFF at WGS84 (lon, lat)."""
    if not raster_path.exists():
        return None
    with rasterio.open(raster_path) as src:
        xs, ys = warp_transform(CRS.from_epsg(4326), src.crs, [lon], [lat])
        x, y = xs[0], ys[0]
        if not (src.bounds.left <= x <= src.bounds.right and src.bounds.bottom <= y <= src.bounds.top):
            return None
        val = next(src.sample([(x, y)]))[0]
        if src.nodata is not None and math.isclose(float(val), float(src.nodata), rel_tol=1e-5):
            return None
        if np.isnan(val):
            return None
        return round(float(val), 4)


def _xyz_to_mercator_bounds(z: int, x: int, y: int) -> tuple[float, float, float, float]:
    n = 2.0**z
    origin_shift = 20037508.342789244
    tile_span = (2.0 * origin_shift) / n
    min_x = -origin_shift + x * tile_span
    max_x = -origin_shift + (x + 1) * tile_span
    max_y = origin_shift - y * tile_span
    min_y = origin_shift - (y + 1) * tile_span
    return (min_x, min_y, max_x, max_y)


def _colorize_rgba(
    data: np.ndarray,
    nodata_mask: np.ndarray,
    palette_name: str,
    vmin: float,
    vmax: float,
    alpha: int = 205,
) -> np.ndarray:
    stops = PALETTES.get(palette_name, PALETTES["no2"])
    norm = np.clip((data - vmin) / max(vmax - vmin, 1e-9), 0.0, 1.0)
    scaled = norm * (len(stops) - 1)
    idx0 = np.floor(scaled).astype(np.int32)
    idx1 = np.minimum(idx0 + 1, len(stops) - 1)
    frac = (scaled - idx0)[..., None]

    lut = np.array(stops, dtype=np.float32)
    rgb = (lut[idx0] * (1.0 - frac) + lut[idx1] * frac).astype(np.uint8)
    rgba = np.zeros((data.shape[0], data.shape[1], 4), dtype=np.uint8)
    rgba[..., :3] = rgb
    rgba[..., 3] = np.where(nodata_mask, 0, alpha).astype(np.uint8)
    return rgba


def render_xyz_tile(
    raster_path: Path,
    z: int,
    x: int,
    y: int,
    palette: str = "no2",
    vmin: float = 0.0,
    vmax: float = 120.0,
    tile_size: int = 256,
) -> bytes:
    """Render a 256x256 RGBA PNG Web Mercator XYZ tile directly from a GeoTIFF."""
    if not raster_path.exists():
        img = Image.new("RGBA", (tile_size, tile_size), (0, 0, 0, 0))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    min_x, min_y, max_x, max_y = _xyz_to_mercator_bounds(z, x, y)
    dst_transform = from_bounds(min_x, min_y, max_x, max_y, tile_size, tile_size)
    dst_arr = np.full((tile_size, tile_size), np.nan, dtype=np.float32)

    with rasterio.open(raster_path) as src:
        reproject(
            source=rasterio.band(src, 1),
            destination=dst_arr,
            src_transform=src.transform,
            src_crs=src.crs,
            src_nodata=src.nodata,
            dst_transform=dst_transform,
            dst_crs=CRS.from_epsg(3857),
            dst_nodata=np.nan,
            resampling=Resampling.bilinear,
        )

    nodata_mask = np.isnan(dst_arr)
    rgba = _colorize_rgba(np.nan_to_num(dst_arr, nan=vmin), nodata_mask, palette, vmin, vmax)
    img = Image.fromarray(rgba, mode="RGBA")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
