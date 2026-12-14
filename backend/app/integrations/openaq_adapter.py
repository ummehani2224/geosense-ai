from typing import Any

from app.core.config import get_settings
from app.integrations.base import ProviderAdapter, ProviderResult
from app.integrations.cpcb_importer import normalize_concentration


class OpenAQAdapter(ProviderAdapter):
    """OpenAQ v3 API adapter with API key header, pagination, rate-limit handling, and unit normalization."""

    provider_name = "openaq_v3"
    BASE_URL = "https://api.openaq.org/v3"

    def is_configured(self) -> bool:
        settings = get_settings()
        return bool(settings.OPENAQ_ENABLED and settings.OPENAQ_API_KEY)

    def _headers(self) -> dict[str, str]:
        return {
            "X-API-Key": get_settings().OPENAQ_API_KEY,
            "Accept": "application/json",
        }

    def discover_locations(
        self,
        bbox: tuple[float, float, float, float],
        parameter: str = "no2",
        limit: int = 50,
    ) -> ProviderResult:
        if not self.is_configured():
            return ProviderResult(
                provider=self.provider_name,
                dataset_name="OpenAQ v3 Locations",
                status="not_configured",
                attribution="OpenAQ Community Air Quality Data (https://openaq.org)",
                license="CC-BY 4.0 / provider-specific open licenses",
                error_message="OPENAQ_ENABLED=false or OPENAQ_API_KEY is not configured.",
            )

        min_lon, min_lat, max_lon, max_lat = bbox
        params = {
            "bbox": f"{min_lon},{min_lat},{max_lon},{max_lat}",
            "limit": min(limit, 100),
            "page": 1,
        }
        try:
            resp = self._request_with_retry("GET", f"{self.BASE_URL}/locations", params=params, headers=self._headers())
            if resp.status_code == 429:
                return ProviderResult(
                    provider=self.provider_name,
                    dataset_name="OpenAQ v3 Locations",
                    status="rate_limited",
                    error_message="OpenAQ rate limit exceeded.",
                )
            resp.raise_for_status()
            payload = resp.json()
            results = payload.get("results", [])
            stations: list[dict[str, Any]] = []
            for loc in results:
                coords = loc.get("coordinates") or {}
                sensors = [
                    s
                    for s in (loc.get("sensors") or [])
                    if (s.get("parameter") or {}).get("name", "").lower() == parameter.lower()
                ]
                if not sensors:
                    continue
                stations.append(
                    {
                        "external_id": f"openaq-{loc.get('id')}",
                        "name": loc.get("name") or f"OpenAQ Station {loc.get('id')}",
                        "latitude": coords.get("latitude"),
                        "longitude": coords.get("longitude"),
                        "sensor_ids": [s.get("id") for s in sensors],
                        "provider": (loc.get("provider") or {}).get("name", "openaq"),
                    }
                )
            return ProviderResult(
                provider=self.provider_name,
                dataset_name="OpenAQ v3 Locations",
                status="available" if stations else "no_data",
                records=stations,
                attribution="OpenAQ v3 (https://openaq.org)",
                license="OpenAQ Data Attribution",
                metadata={"matched_locations": len(stations), "bbox": bbox},
            )
        except Exception as exc:
            return ProviderResult(
                provider=self.provider_name,
                dataset_name="OpenAQ v3 Locations",
                status="temporarily_unavailable",
                error_message=str(exc),
            )

    def fetch_sensor_measurements(
        self,
        sensor_id: int,
        date_from: str,
        date_to: str,
        pollutant: str = "NO2",
        limit: int = 200,
    ) -> ProviderResult:
        if not self.is_configured():
            return ProviderResult(
                provider=self.provider_name,
                dataset_name="OpenAQ v3 Measurements",
                status="not_configured",
                error_message="OPENAQ_API_KEY not configured.",
            )
        try:
            resp = self._request_with_retry(
                "GET",
                f"{self.BASE_URL}/sensors/{sensor_id}/measurements",
                params={"datetime_from": date_from, "datetime_to": date_to, "limit": min(limit, 1000)},
                headers=self._headers(),
            )
            if resp.status_code == 429:
                return ProviderResult(
                    provider=self.provider_name,
                    dataset_name="OpenAQ v3 Measurements",
                    status="rate_limited",
                    error_message="OpenAQ API rate limited.",
                )
            resp.raise_for_status()
            rows = resp.json().get("results", [])
            records: list[dict[str, Any]] = []
            for r in rows:
                val = r.get("value")
                if val is None or float(val) < 0:
                    continue
                unit = (r.get("parameter") or {}).get("units", "ug/m3")
                norm_val, norm_unit = normalize_concentration(pollutant, float(val), unit)
                period = r.get("period") or {}
                observed_at = (period.get("datetimeTo") or {}).get("utc") or (period.get("datetimeFrom") or {}).get(
                    "utc"
                )
                if not observed_at:
                    continue
                records.append(
                    {
                        "sensor_id": sensor_id,
                        "pollutant": pollutant.upper(),
                        "concentration": norm_val,
                        "unit": norm_unit,
                        "observed_at": observed_at,
                    }
                )
            return ProviderResult(
                provider=self.provider_name,
                dataset_name="OpenAQ v3 Measurements",
                status="available" if records else "no_data",
                records=records,
                attribution="OpenAQ v3 (https://openaq.org)",
                license="OpenAQ Data Attribution",
            )
        except Exception as exc:
            return ProviderResult(
                provider=self.provider_name,
                dataset_name="OpenAQ v3 Measurements",
                status="temporarily_unavailable",
                error_message=str(exc),
            )
