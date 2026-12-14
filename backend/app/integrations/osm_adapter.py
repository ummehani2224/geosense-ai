import hashlib
import json
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.integrations.base import ProviderAdapter, ProviderResult


class OpenStreetMapAdapter(ProviderAdapter):
    """Polite, disk-cached OSM geographical feature extractor (road density & built-up proxies)."""

    provider_name = "openstreetmap"
    OVERPASS_URL = "https://overpass-api.de/api/interpreter"

    def _cache_file(self, cache_key: str) -> Path:
        root = get_settings().storage_root / "osm_cache"
        root.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(cache_key.encode("utf-8")).hexdigest()[:16]
        return root / f"osm_{digest}.json"

    def fetch_regional_geofeatures(
        self,
        bbox: tuple[float, float, float, float],
        allow_network: bool = False,
    ) -> ProviderResult:
        """Fetch or read cached OSM road & built-up/industrial feature counts for a bounding box."""
        min_lon, min_lat, max_lon, max_lat = bbox
        key = f"{min_lon:.3f},{min_lat:.3f},{max_lon:.3f},{max_lat:.3f}"
        cache_path = self._cache_file(key)

        if cache_path.exists():
            data = json.loads(cache_path.read_text(encoding="utf-8"))
            return ProviderResult(
                provider=self.provider_name,
                dataset_name="OSM Road & Land-Use Features (Cached)",
                status="available",
                records=[data],
                attribution="© OpenStreetMap contributors (ODbL)",
                license="Open Database License (ODbL 1.0)",
                metadata={"cache_hit": True},
            )

        if not allow_network:
            return ProviderResult(
                provider=self.provider_name,
                dataset_name="OSM Road & Land-Use Features",
                status="no_data",
                attribution="© OpenStreetMap contributors (ODbL)",
                license="ODbL 1.0",
                error_message="No local OSM extract cached for this bbox; run ingestion with allow_network=true or supply an OSM PBF/GeoJSON extract.",
            )

        query = f"""
        [out:json][timeout:25];
        (
          way["highway"~"motorway|trunk|primary|secondary"]({min_lat},{min_lon},{max_lat},{max_lon});
          way["landuse"~"industrial|commercial|residential"]({min_lat},{min_lon},{max_lat},{max_lon});
        );
        out count;
        """
        try:
            resp = self._request_with_retry(
                "POST",
                self.OVERPASS_URL,
                headers={"User-Agent": "GeoSense-AI/1.0 (Academic Air Quality Research)"},
                params={"data": query},
                timeout=30.0,
            )
            if resp.status_code == 429:
                return ProviderResult(
                    provider=self.provider_name,
                    dataset_name="OSM Road & Land-Use Features",
                    status="rate_limited",
                    error_message="Overpass API rate limited; retry later or use Geofabrik extracts.",
                )
            resp.raise_for_status()
            elements = resp.json().get("elements", [])
            tags = elements[0].get("tags", {}) if elements else {}
            record: dict[str, Any] = {
                "bbox": list(bbox),
                "way_count": int(tags.get("ways", 0)),
                "node_count": int(tags.get("nodes", 0)),
            }
            cache_path.write_text(json.dumps(record, indent=2), encoding="utf-8")
            return ProviderResult(
                provider=self.provider_name,
                dataset_name="OSM Road & Land-Use Features",
                status="available",
                records=[record],
                attribution="© OpenStreetMap contributors (ODbL)",
                license="ODbL 1.0",
                metadata={"cache_hit": False},
            )
        except Exception as exc:
            return ProviderResult(
                provider=self.provider_name,
                dataset_name="OSM Road & Land-Use Features",
                status="temporarily_unavailable",
                error_message=str(exc),
            )
