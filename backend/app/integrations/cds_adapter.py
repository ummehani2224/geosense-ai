from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.integrations.base import ProviderAdapter, ProviderResult


class CopernicusCDSAdapter(ProviderAdapter):
    """Optional Copernicus Climate Data Store (ERA5 / ERA5-Land) adapter using cdsapi."""

    provider_name = "copernicus_cds"

    def is_configured(self) -> bool:
        settings = get_settings()
        return bool(settings.CDS_ENABLED and settings.CDS_API_KEY)

    def download_era5_reanalysis(
        self,
        bbox: tuple[float, float, float, float],
        year: str,
        month: str,
        days: list[str],
        output_path: Path,
        variables: list[str] | None = None,
    ) -> ProviderResult:
        if not self.is_configured():
            return ProviderResult(
                provider=self.provider_name,
                dataset_name="ERA5-Land Hourly Reanalysis",
                status="not_configured",
                attribution="Copernicus Climate Change Service (C3S) ERA5",
                license="Copernicus License",
                error_message="CDS_ENABLED=false or CDS_API_KEY is not configured.",
            )
        try:
            import cdsapi
        except ImportError:
            return ProviderResult(
                provider=self.provider_name,
                dataset_name="ERA5-Land Hourly Reanalysis",
                status="not_configured",
                error_message="cdsapi package is not installed. Install backend/requirements-full.txt.",
            )

        settings = get_settings()
        min_lon, min_lat, max_lon, max_lat = bbox
        # CDS area format: [North, West, South, East]
        area = [max_lat, min_lon, min_lat, max_lon]
        req_vars = variables or [
            "2m_temperature",
            "10m_u_component_of_wind",
            "10m_v_component_of_wind",
            "surface_pressure",
            "total_precipitation",
            "boundary_layer_height",
        ]
        try:
            client = cdsapi.Client(url=settings.CDS_API_URL, key=settings.CDS_API_KEY, quiet=True)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            client.retrieve(
                "reanalysis-era5-single-levels",
                {
                    "product_type": "reanalysis",
                    "variable": req_vars,
                    "year": year,
                    "month": month,
                    "day": days,
                    "time": [f"{h:02d}:00" for h in range(0, 24, 3)],
                    "area": area,
                    "format": "netcdf",
                },
                str(output_path),
            )
            return ProviderResult(
                provider=self.provider_name,
                dataset_name="ERA5 Reanalysis NetCDF",
                status="available",
                records=[{"file_path": str(output_path), "variables": req_vars, "area_nwse": area}],
                attribution="Contains modified Copernicus Climate Change Service information",
                license="Copernicus License",
            )
        except Exception as exc:
            return ProviderResult(
                provider=self.provider_name,
                dataset_name="ERA5 Reanalysis NetCDF",
                status="temporarily_unavailable",
                error_message=str(exc),
            )
