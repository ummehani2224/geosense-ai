from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.integrations.base import ProviderAdapter, ProviderResult


class GoogleEarthEngineAdapter(ProviderAdapter):
    """Official Google Earth Engine Python API adapter for Sentinel-5P, Sentinel-2, SRTM & ERA5-Land."""

    provider_name = "google_earth_engine"
    DATASETS = {
        "sentinel5p_no2": "COPERNICUS/S5P/OFFL/L3_NO2",
        "sentinel2_sr": "COPERNICUS/S2_SR_HARMONIZED",
        "srtm_dem": "USGS/SRTMGL1_003",
        "era5_land": "ECMWF/ERA5_LAND/HOURLY",
    }

    def is_configured(self) -> bool:
        settings = get_settings()
        return bool(settings.GEE_ENABLED and settings.GEE_PROJECT_ID)

    def _initialize_ee(self) -> tuple[Any | None, str | None]:
        settings = get_settings()
        if not self.is_configured():
            return None, "GEE_ENABLED=false or GEE_PROJECT_ID is not configured."
        try:
            import ee
        except ImportError:
            return None, "earthengine-api package is not installed. Install backend/requirements-full.txt."

        try:
            creds_path = settings.GOOGLE_APPLICATION_CREDENTIALS
            if creds_path and Path(creds_path).exists():
                credentials = ee.ServiceAccountCredentials(email=None, key_file=creds_path)
                ee.Initialize(credentials=credentials, project=settings.GEE_PROJECT_ID)
            else:
                ee.Initialize(project=settings.GEE_PROJECT_ID)
            return ee, None
        except Exception as exc:
            return None, f"Earth Engine authentication failed: {exc}"

    def fetch_sentinel5p_no2_stats(
        self,
        bounds: tuple[float, float, float, float],
        start_date: str,
        end_date: str,
    ) -> ProviderResult:
        """Fetch tropospheric NO2 column density statistics (mol/m2) with QA filtering."""
        ee, err = self._initialize_ee()
        if err or ee is None:
            return ProviderResult(
                provider=self.provider_name,
                dataset_name=self.DATASETS["sentinel5p_no2"],
                status="not_configured" if not self.is_configured() else "temporarily_unavailable",
                attribution="Copernicus Sentinel-5P TROPOMI processed by ESA via Google Earth Engine",
                license="Copernicus Sentinel Data Terms (open access)",
                error_message=err,
            )

        try:
            region = ee.Geometry.Rectangle(list(bounds))
            collection = (
                ee.ImageCollection(self.DATASETS["sentinel5p_no2"])
                .filterBounds(region)
                .filterDate(start_date, end_date)
                .select(["tropospheric_NO2_column_number_density", "cloud_fraction"])
            )

            def _mask_cloudy(img: Any) -> Any:
                cloud_mask = img.select("cloud_fraction").lt(0.3)
                return img.select("tropospheric_NO2_column_number_density").updateMask(cloud_mask)

            cleaned = collection.map(_mask_cloudy)
            count = int(cleaned.size().getInfo())
            if count == 0:
                return ProviderResult(
                    provider=self.provider_name,
                    dataset_name=self.DATASETS["sentinel5p_no2"],
                    status="no_data",
                    attribution="Copernicus Sentinel-5P TROPOMI processed by ESA via Google Earth Engine",
                    license="Copernicus Sentinel Data Terms",
                    metadata={"image_count": 0, "bounds": bounds, "start_date": start_date, "end_date": end_date},
                )

            mean_img = cleaned.mean()
            stats = mean_img.reduceRegion(
                reducer=ee.Reducer.mean().combine(ee.Reducer.minMax(), sharedInputs=True),
                geometry=region,
                scale=1113.2,
                maxPixels=1e8,
            ).getInfo()

            return ProviderResult(
                provider=self.provider_name,
                dataset_name=self.DATASETS["sentinel5p_no2"],
                status="available",
                records=[
                    {
                        "observation_window": [start_date, end_date],
                        "mean_tropospheric_no2_mol_m2": stats.get("tropospheric_NO2_column_number_density_mean"),
                        "min_tropospheric_no2_mol_m2": stats.get("tropospheric_NO2_column_number_density_min"),
                        "max_tropospheric_no2_mol_m2": stats.get("tropospheric_NO2_column_number_density_max"),
                        "unit": "mol/m2",
                        "native_sensor_resolution": "~3.5 km x 5.5 km (TROPOMI native footprint; L3 gridding ~1.1 km)",
                        "cloud_fraction_filter": "< 0.3",
                        "image_count": count,
                    }
                ],
                metadata={
                    "native_resolution_m": "3500x5500",
                    "l3_grid_spacing_m": 1113.2,
                    "qa_filter": "cloud_fraction < 0.3; L3 pre-filtered qa_value > 0.75",
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                },
                attribution="Copernicus Sentinel-5P TROPOMI processed by ESA via Google Earth Engine",
                license="Copernicus Sentinel Data Terms",
            )
        except Exception as exc:
            return ProviderResult(
                provider=self.provider_name,
                dataset_name=self.DATASETS["sentinel5p_no2"],
                status="temporarily_unavailable",
                attribution="Copernicus Sentinel-5P TROPOMI",
                error_message=str(exc),
            )

    def fetch_sentinel2_ndvi_stats(
        self,
        bounds: tuple[float, float, float, float],
        start_date: str,
        end_date: str,
    ) -> ProviderResult:
        """Compute cloud-masked NDVI = (B8 - B4) / (B8 + B4) from Sentinel-2 SR Harmonized."""
        ee, err = self._initialize_ee()
        if err or ee is None:
            return ProviderResult(
                provider=self.provider_name,
                dataset_name=self.DATASETS["sentinel2_sr"],
                status="not_configured" if not self.is_configured() else "temporarily_unavailable",
                attribution="Copernicus Sentinel-2 MSI via Google Earth Engine",
                error_message=err,
            )

        try:
            region = ee.Geometry.Rectangle(list(bounds))

            def _mask_s2_and_ndvi(img: Any) -> Any:
                qa = img.select("QA60")
                mask = qa.bitwiseAnd(1 << 10).eq(0).And(qa.bitwiseAnd(1 << 11).eq(0))
                ndvi = img.updateMask(mask).normalizedDifference(["B8", "B4"]).rename("NDVI")
                return ndvi

            ndvi_col = (
                ee.ImageCollection(self.DATASETS["sentinel2_sr"])
                .filterBounds(region)
                .filterDate(start_date, end_date)
                .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 20))
                .map(_mask_s2_and_ndvi)
            )
            stats = ndvi_col.median().reduceRegion(
                reducer=ee.Reducer.mean(),
                geometry=region,
                scale=100,
                maxPixels=1e8,
            ).getInfo()

            return ProviderResult(
                provider=self.provider_name,
                dataset_name=self.DATASETS["sentinel2_sr"],
                status="available",
                records=[{"mean_ndvi": stats.get("NDVI"), "native_resolution_m": 10}],
                attribution="Copernicus Sentinel-2 MSI via Google Earth Engine",
                license="Copernicus Sentinel Data Terms",
            )
        except Exception as exc:
            return ProviderResult(
                provider=self.provider_name,
                dataset_name=self.DATASETS["sentinel2_sr"],
                status="temporarily_unavailable",
                error_message=str(exc),
            )
