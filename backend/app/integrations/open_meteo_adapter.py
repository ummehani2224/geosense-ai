from datetime import datetime, timezone
from typing import Any

from app.core.config import get_settings
from app.integrations.base import ProviderAdapter, ProviderResult


class OpenMeteoAdapter(ProviderAdapter):
    """Official Open-Meteo adapter keeping historical archive strictly separate from operational forecasts."""

    provider_name = "open_meteo"
    HOURLY_VARS = [
        "temperature_2m",
        "relative_humidity_2m",
        "wind_speed_10m",
        "wind_direction_10m",
        "precipitation",
        "surface_pressure",
        "boundary_layer_height",
    ]

    def is_configured(self) -> bool:
        return bool(get_settings().OPEN_METEO_ENABLED)

    def fetch_historical_weather(
        self,
        latitude: float,
        longitude: float,
        start_date: str,
        end_date: str,
    ) -> ProviderResult:
        """Fetch historical reanalysis observations (ERA5 via Open-Meteo Archive API)."""
        if not self.is_configured():
            return ProviderResult(
                provider=self.provider_name,
                dataset_name="Open-Meteo Historical Reanalysis",
                status="not_configured",
                error_message="OPEN_METEO_ENABLED is false.",
            )
        settings = get_settings()
        archive_vars = [v for v in self.HOURLY_VARS if v != "boundary_layer_height"]
        params: dict[str, Any] = {
            "latitude": latitude,
            "longitude": longitude,
            "start_date": start_date,
            "end_date": end_date,
            "hourly": ",".join(archive_vars),
            "timezone": "UTC",
        }
        if settings.OPEN_METEO_API_KEY:
            params["apikey"] = settings.OPEN_METEO_API_KEY

        try:
            resp = self._request_with_retry("GET", f"{settings.OPEN_METEO_ARCHIVE_URL}/archive", params=params)
            if resp.status_code == 429:
                return ProviderResult(
                    provider=self.provider_name,
                    dataset_name="Open-Meteo Historical Reanalysis",
                    status="rate_limited",
                    error_message="Open-Meteo archive rate limit exceeded.",
                )
            resp.raise_for_status()
            hourly = resp.json().get("hourly", {})
            times = hourly.get("time", [])
            records: list[dict[str, Any]] = []
            for idx, ts in enumerate(times):
                records.append(
                    {
                        "observed_at": f"{ts}:00+00:00" if len(ts) == 16 else ts,
                        "temperature": hourly.get("temperature_2m", [None])[idx],
                        "humidity": hourly.get("relative_humidity_2m", [None])[idx],
                        "wind_speed": hourly.get("wind_speed_10m", [None])[idx],
                        "wind_direction": hourly.get("wind_direction_10m", [None])[idx],
                        "precipitation": hourly.get("precipitation", [None])[idx],
                        "pressure": hourly.get("surface_pressure", [None])[idx],
                        "boundary_layer_height": None,
                        "data_stream": "historical_reanalysis",
                    }
                )
            return ProviderResult(
                provider=self.provider_name,
                dataset_name="Open-Meteo Historical Reanalysis",
                status="available" if records else "no_data",
                records=records,
                attribution="Open-Meteo.com Weather API (ERA5 Reanalysis)",
                license="CC-BY 4.0",
            )
        except Exception as exc:
            return ProviderResult(
                provider=self.provider_name,
                dataset_name="Open-Meteo Historical Reanalysis",
                status="temporarily_unavailable",
                error_message=str(exc),
            )

    def fetch_operational_forecast(
        self,
        latitude: float,
        longitude: float,
        forecast_days: int = 10,
    ) -> ProviderResult:
        """Fetch operational NWP weather forecast (up to 10-16 days, strictly for future pollution forecasting)."""
        if not self.is_configured():
            return ProviderResult(
                provider=self.provider_name,
                dataset_name="Open-Meteo Operational Forecast",
                status="not_configured",
                error_message="OPEN_METEO_ENABLED is false.",
            )
        settings = get_settings()
        params: dict[str, Any] = {
            "latitude": latitude,
            "longitude": longitude,
            "hourly": ",".join(self.HOURLY_VARS),
            "forecast_days": min(max(forecast_days, 1), 16),
            "timezone": "UTC",
        }
        if settings.OPEN_METEO_API_KEY:
            params["apikey"] = settings.OPEN_METEO_API_KEY

        try:
            resp = self._request_with_retry("GET", f"{settings.OPEN_METEO_BASE_URL}/forecast", params=params)
            if resp.status_code == 429:
                return ProviderResult(
                    provider=self.provider_name,
                    dataset_name="Open-Meteo Operational Forecast",
                    status="rate_limited",
                    error_message="Open-Meteo forecast rate limit exceeded.",
                )
            resp.raise_for_status()
            hourly = resp.json().get("hourly", {})
            times = hourly.get("time", [])
            issued_at = datetime.now(timezone.utc).isoformat()
            records: list[dict[str, Any]] = []
            for idx, ts in enumerate(times):
                records.append(
                    {
                        "issued_at": issued_at,
                        "valid_at": f"{ts}:00+00:00" if len(ts) == 16 else ts,
                        "forecast_variables": {
                            "temperature": hourly.get("temperature_2m", [None])[idx],
                            "humidity": hourly.get("relative_humidity_2m", [None])[idx],
                            "wind_speed": hourly.get("wind_speed_10m", [None])[idx],
                            "wind_direction": hourly.get("wind_direction_10m", [None])[idx],
                            "precipitation": hourly.get("precipitation", [None])[idx],
                            "pressure": hourly.get("surface_pressure", [None])[idx],
                            "boundary_layer_height": hourly.get("boundary_layer_height", [None])[idx],
                        },
                        "data_stream": "operational_forecast",
                    }
                )
            return ProviderResult(
                provider=self.provider_name,
                dataset_name="Open-Meteo Operational Forecast",
                status="available" if records else "no_data",
                records=records,
                attribution="Open-Meteo.com Operational Weather Forecast API",
                license="CC-BY 4.0",
            )
        except Exception as exc:
            return ProviderResult(
                provider=self.provider_name,
                dataset_name="Open-Meteo Operational Forecast",
                status="temporarily_unavailable",
                error_message=str(exc),
            )
