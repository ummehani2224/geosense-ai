from datetime import datetime, timezone
from typing import Any

import numpy as np
from pyproj import CRS, Transformer
from shapely.geometry import MultiPoint, Polygon, mapping
from sklearn.cluster import DBSCAN
from sklearn.ensemble import IsolationForest

from app.geospatial.grid import polygon_area_km2, utm_epsg_for_lonlat


def detect_spatial_hotspots(
    lons: np.ndarray,
    lats: np.ndarray,
    values_ug_m3: np.ndarray,
    threshold_ug_m3: float = 55.0,
    eps_meters: float = 2500.0,
    min_samples: int = 4,
    historical_hotspot_centroids: list[tuple[float, float]] | None = None,
) -> dict[str, Any]:
    """Detect high-NO2 spatial clusters (UTM-projected DBSCAN) and statistical anomalies (Isolation Forest)."""
    vals = np.asarray(values_ug_m3, dtype=np.float64).ravel()
    lon_arr = np.asarray(lons, dtype=np.float64).ravel()
    lat_arr = np.asarray(lats, dtype=np.float64).ravel()

    # Isolation Forest anomaly detection across grid cells
    anomalies: list[dict[str, Any]] = []
    if len(vals) >= 12:
        iso = IsolationForest(contamination=0.05, random_state=42)
        feat = np.column_stack([vals, lon_arr, lat_arr])
        labels = iso.fit_predict(feat)
        scores = iso.decision_function(feat)
        high_anom_idx = np.where((labels == -1) & (vals >= np.percentile(vals, 85)))[0]
        for idx in high_anom_idx[:15]:
            anomalies.append(
                {
                    "longitude": round(float(lon_arr[idx]), 5),
                    "latitude": round(float(lat_arr[idx]), 5),
                    "concentration_ug_m3": round(float(vals[idx]), 2),
                    "anomaly_score": round(float(-scores[idx]), 4),
                }
            )

    high_mask = vals >= threshold_ug_m3
    if int(np.sum(high_mask)) < min_samples:
        return {
            "threshold_ug_m3": threshold_ug_m3,
            "hotspots": [],
            "anomalies": anomalies,
            "detected_at": datetime.now(timezone.utc).isoformat(),
        }

    h_lons = lon_arr[high_mask]
    h_lats = lat_arr[high_mask]
    h_vals = vals[high_mask]

    epsg = utm_epsg_for_lonlat(float(np.mean(h_lons)), float(np.mean(h_lats)))
    to_utm = Transformer.from_crs(CRS.from_epsg(4326), CRS.from_epsg(epsg), always_xy=True)
    xs, ys = to_utm.transform(h_lons, h_lats)
    utm_pts = np.column_stack([xs, ys])

    clustering = DBSCAN(eps=eps_meters, min_samples=min_samples).fit(utm_pts)
    cluster_ids = sorted({int(c) for c in clustering.labels_ if c != -1})

    hotspots: list[dict[str, Any]] = []
    for cid in cluster_ids:
        mask = clustering.labels_ == cid
        c_lons = h_lons[mask]
        c_lats = h_lats[mask]
        c_vals = h_vals[mask]

        mp = MultiPoint(list(zip(c_lons.tolist(), c_lats.tolist(), strict=False)))
        hull = mp.convex_hull
        if not isinstance(hull, Polygon):
            hull = mp.buffer(0.006)
        else:
            hull = hull.buffer(0.003)

        centroid = hull.centroid
        area_km2 = polygon_area_km2(hull)
        intensity = round(float(np.mean(c_vals)), 2)

        # Estimate persistence from historical overlap when available
        persistence = 0.65
        if historical_hotspot_centroids:
            near = sum(
                1
                for (hlon, hlat) in historical_hotspot_centroids
                if ((hlon - centroid.x) ** 2 + (hlat - centroid.y) ** 2) ** 0.5 < 0.04
            )
            persistence = round(min(1.0, 0.4 + 0.15 * near), 2)

        severity = "critical" if intensity >= 80 else ("high" if intensity >= 65 else "elevated")
        hotspots.append(
            {
                "cluster_id": cid,
                "wkt": hull.wkt,
                "geometry": mapping(hull),
                "centroid": [round(float(centroid.x), 5), round(float(centroid.y), 5)],
                "intensity": intensity,
                "max_ug_m3": round(float(np.max(c_vals)), 2),
                "persistence": persistence,
                "cell_count": int(np.sum(mask)),
                "area_km2": area_km2,
                "severity": severity,
            }
        )

    hotspots.sort(key=lambda h: (h["intensity"], h["persistence"]), reverse=True)
    return {
        "threshold_ug_m3": threshold_ug_m3,
        "utm_epsg": epsg,
        "hotspots": hotspots,
        "anomalies": anomalies,
        "detected_at": datetime.now(timezone.utc).isoformat(),
    }
