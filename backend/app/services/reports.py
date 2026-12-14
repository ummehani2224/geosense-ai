import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
from typing import Any

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import City, Hotspot, MLModel, Prediction, Report
from app.repositories.geo_repo import GeoRepository
from app.utils.geo import wkt_to_geojson


def generate_environmental_report(
    db: Session,
    *,
    city_id: int,
    report_type: str,
    user_id: int | None = None,
    pollutant: str = "NO2",
    start_date: str | None = None,
    end_date: str | None = None,
) -> Report:
    """Generate PDF, CSV, GeoJSON, or GeoTIFF environmental report with provenance, uncertainty & limitations."""
    city = db.get(City, city_id)
    if not city:
        raise ValueError(f"City {city_id} not found.")

    repo = GeoRepository(db)
    observations, total_obs = repo.get_observations(city_id=city_id, pollutant=pollutant.upper(), limit=1000)
    stations = repo.list_stations(city_id=city_id, pollutant=pollutant.upper())
    latest_pred = repo.get_latest_prediction(city_id=city_id, pollutant=pollutant.upper(), prediction_type="downscaling")
    active_model = db.get(MLModel, latest_pred.model_id) if (latest_pred and latest_pred.model_id) else repo.get_active_model()
    hotspots = list(db.scalars(select(Hotspot).where(Hotspot.city_id == city_id).order_by(Hotspot.intensity.desc())).all())

    report_dir = get_settings().storage_root / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    city_slug = city.name.lower().replace(" ", "_")

    if report_type in {"daily_pdf", "weekly_pdf"}:
        out_path = report_dir / f"geosense_{city_slug}_{report_type}_{stamp}.pdf"
        _write_pdf_report(
            out_path=out_path,
            city=city,
            report_type=report_type,
            pollutant=pollutant.upper(),
            observations=observations,
            total_obs=total_obs,
            stations=stations,
            prediction=latest_pred,
            model=active_model,
            hotspots=hotspots,
            date_window=(start_date, end_date),
        )
    elif report_type == "csv_export":
        out_path = report_dir / f"geosense_{city_slug}_{pollutant.lower()}_{stamp}.csv"
        with out_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(
                ["observation_id", "station_id", "station_name", "pollutant", "concentration", "unit", "observed_at", "quality_flag", "provenance"]
            )
            for o in observations:
                writer.writerow(
                    [
                        o["id"],
                        o["station_id"],
                        o["station_name"],
                        o["pollutant"],
                        o["concentration"],
                        o["unit"],
                        o["observed_at"].isoformat(),
                        o["quality_flag"],
                        o["data_provenance"],
                    ]
                )
    elif report_type == "geojson_export":
        out_path = report_dir / f"geosense_{city_slug}_{pollutant.lower()}_{stamp}.geojson"
        features: list[dict[str, Any]] = []
        for s in stations:
            if s.get("geometry"):
                features.append(
                    {
                        "type": "Feature",
                        "geometry": s["geometry"],
                        "properties": {
                            "feature_type": "monitoring_station",
                            "station_id": s["id"],
                            "name": s["name"],
                            "provider": s["provider"],
                            "latest_no2_ug_m3": s["latest_no2_ug_m3"],
                        },
                    }
                )
        for h in hotspots:
            geom = wkt_to_geojson(h.geometry)
            if geom:
                features.append(
                    {
                        "type": "Feature",
                        "geometry": geom,
                        "properties": {
                            "feature_type": "hotspot_cluster",
                            "hotspot_id": h.id,
                            "intensity_ug_m3": h.intensity,
                            "persistence": h.persistence,
                            "disclaimer": "Spatial cluster only; not validated facility-level source attribution.",
                        },
                    }
                )
        fc = {
            "type": "FeatureCollection",
            "metadata": {
                "platform": "GeoSense AI",
                "city": city.name,
                "pollutant": pollutant.upper(),
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "model_version": active_model.version if active_model else None,
            },
            "features": features,
        }
        out_path.write_text(json.dumps(fc, indent=2), encoding="utf-8")
    elif report_type == "geotiff_export":
        if not latest_pred or not latest_pred.raster_uri or not Path(latest_pred.raster_uri).exists():
            raise ValueError("No downscaled GeoTIFF prediction is available for this city yet. Run downscaling first.")
        out_path = report_dir / f"geosense_{city_slug}_{pollutant.lower()}_{stamp}.tif"
        shutil.copyfile(latest_pred.raster_uri, out_path)
    else:
        raise ValueError(f"Unsupported report_type '{report_type}'.")

    report = Report(
        user_id=user_id,
        city_id=city_id,
        report_type=report_type,
        file_uri=str(out_path),
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


def _write_pdf_report(
    *,
    out_path: Path,
    city: City,
    report_type: str,
    pollutant: str,
    observations: list[dict[str, Any]],
    total_obs: int,
    stations: list[dict[str, Any]],
    prediction: Prediction | None,
    model: MLModel | None,
    hotspots: list[Hotspot],
    date_window: tuple[str | None, str | None],
) -> None:
    c = canvas.Canvas(str(out_path), pagesize=A4)
    w, h = A4
    y = h - 2.2 * cm

    c.setFillColorRGB(0.08, 0.16, 0.13)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(2 * cm, y, "GeoSense AI — Environmental Risk & Air Quality Report")
    y -= 0.7 * cm
    c.setFont("Helvetica", 10)
    c.setFillColorRGB(0.35, 0.43, 0.39)
    c.drawString(2 * cm, y, f"Intelligence beyond the visible  |  Region: {city.name}, {city.state}, {city.country}  |  Pollutant: {pollutant}")
    y -= 0.55 * cm
    c.drawString(2 * cm, y, f"Report Type: {report_type.upper()}  |  Generated (UTC): {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    if date_window[0] or date_window[1]:
        y -= 0.5 * cm
        c.drawString(2 * cm, y, f"Requested Window: {date_window[0] or 'start'} to {date_window[1] or 'latest'}")

    y -= 0.9 * cm
    c.setStrokeColorRGB(0.88, 0.91, 0.89)
    c.line(2 * cm, y, w - 2 * cm, y)
    y -= 0.8 * cm

    is_demo = any(o["data_provenance"] == "demonstration_synthetic" for o in observations)
    c.setFillColorRGB(0.08, 0.16, 0.13)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(2 * cm, y, "1. Data Provenance & Observation Summary")
    y -= 0.6 * cm
    c.setFont("Helvetica", 10)

    vals = [o["concentration"] for o in observations]
    mean_obs = f"{sum(vals)/len(vals):.2f} ug/m3" if vals else "Unavailable (no observations)"
    max_obs = f"{max(vals):.2f} ug/m3" if vals else "Unavailable"
    lines = [
        f"Data Provenance: {'SYNTHETIC DEMONSTRATION DATASET (local dev only)' if is_demo else ('Persisted Ground Observations' if vals else 'No Observations Available')}",
        f"Monitoring Stations: {len(stations)}   |   Persisted Observations: {total_obs}",
        f"Ground-Level {pollutant} Mean: {mean_obs}   |   Peak Observed: {max_obs}",
    ]
    for ln in lines:
        c.drawString(2.2 * cm, y, ln)
        y -= 0.52 * cm

    y -= 0.4 * cm
    c.setFont("Helvetica-Bold", 12)
    c.drawString(2 * cm, y, "2. AI Spatial Downscaling & Model Validation")
    y -= 0.6 * cm
    c.setFont("Helvetica", 10)
    if model and model.evaluation_metrics:
        m = model.evaluation_metrics
        unc = m.get("uncertainty", {})
        model_lines = [
            f"Active Model: {model.model_name} (v{model.version}, type={model.model_type})",
            f"Temporal Holdout Metrics: MAE={m.get('mae')} ug/m3, RMSE={m.get('rmse')} ug/m3, R2={m.get('r2')}, MBE={m.get('mbe')}",
            f"Uncertainty Calibration: 80% interval empirical coverage={unc.get('empirical_coverage_80pct')}, mean width={unc.get('mean_interval_width_ug_m3')} ug/m3",
        ]
    else:
        model_lines = ["Model Status: No trained model artifact registered for this dataset yet."]
    if prediction and prediction.prediction_metadata:
        pm = prediction.prediction_metadata
        model_lines.append(
            f"Latest Fine-Grid Estimate ({prediction.grid_resolution}m): Mean={pm.get('mean_ug_m3')} ug/m3, "
            f"P90={pm.get('p90_ug_m3')} ug/m3, Mean Uncertainty=+/-{pm.get('mean_uncertainty_ug_m3')} ug/m3"
        )
    for ln in model_lines:
        c.drawString(2.2 * cm, y, ln[:102])
        y -= 0.52 * cm

    y -= 0.4 * cm
    c.setFont("Helvetica-Bold", 12)
    c.drawString(2 * cm, y, "3. Spatial Hotspot Summary")
    y -= 0.6 * cm
    c.setFont("Helvetica", 10)
    c.drawString(2.2 * cm, y, f"Detected Elevated Spatial Clusters: {len(hotspots)}")
    y -= 0.52 * cm
    for idx, hs in enumerate(hotspots[:5], start=1):
        c.drawString(
            2.4 * cm,
            y,
            f"Cluster #{idx}: Mean Intensity = {hs.intensity:.2f} ug/m3 | Persistence Score = {hs.persistence:.2f}",
        )
        y -= 0.48 * cm

    y -= 0.5 * cm
    c.setFont("Helvetica-Bold", 12)
    c.drawString(2 * cm, y, "4. Scientific Limitations & Methodology Notice")
    y -= 0.6 * cm
    c.setFont("Helvetica", 9)
    c.setFillColorRGB(0.32, 0.38, 0.35)
    limitations = [
        "- Satellite Sentinel-5P TROPOMI measures tropospheric vertical column density (mol/m2) at ~3.5x5.5 km native footprint.",
        "- Fine-grid (500 m) maps are AI-estimated ground-level concentrations (ug/m3), NOT native fine-resolution satellite imagery.",
        "- Feature importance (SHAP) describes statistical associations within the model and does not prove emission causality.",
        "- Hotspot clusters reflect spatial concentration density and do not attribute emissions to specific facilities without source apportionment.",
    ]
    for ln in limitations:
        c.drawString(2.2 * cm, y, ln)
        y -= 0.48 * cm

    c.showPage()
    c.save()
