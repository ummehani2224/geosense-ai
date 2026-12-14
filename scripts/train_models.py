"""Train downscaling baselines, ML ensembles, and multi-horizon forecaster from persisted DB records."""
import argparse
import json
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select

from app.core.database import Base, SessionLocal, engine
import app.models  # noqa: F401
from app.models import City, JobStatus, ProcessingJob
from app.ml.forecast_10day import train_all_supported_pollutants_for_city
from app.services.jobs import execute_downscaling_job, execute_training_job


def main() -> None:
    parser = argparse.ArgumentParser(description="Train GeoSense AI ML models and optionally run 500m inference.")
    parser.add_argument("--city", default="Delhi NCR", help="City name (default: Delhi NCR)")
    parser.add_argument("--pollutant", default="NO2", help="Pollutant code (default: NO2)")
    parser.add_argument("--run-inference", action="store_true", help="Also run 500m downscaling inference after training")
    parser.add_argument("--skip-10day", action="store_true", help="Skip 10-day multi-pollutant forecast training")
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        city = db.scalar(select(City).where(City.name.ilike(f"%{args.city}%")))
        if not city:
            raise SystemExit(f"City matching '{args.city}' not found. Run scripts/import_sample_data.py first.")
        job = ProcessingJob(
            job_type="ml_training",
            status=JobStatus.PENDING.value,
            progress=0,
            parameters={"city_id": city.id, "pollutant": args.pollutant.upper(), "include_forecasting": True},
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        job_id = job.id
    finally:
        db.close()

    execute_training_job(job_id)

    db = SessionLocal()
    try:
        done = db.get(ProcessingJob, job_id)
        print("Training job:", json.dumps({"id": done.id, "status": done.status, "error": done.error_message, "parameters": done.parameters}, indent=2, default=str))
        if args.run_inference and done.status == JobStatus.COMPLETED.value:
            ds_job = ProcessingJob(
                job_type="downscaling",
                status=JobStatus.PENDING.value,
                progress=0,
                parameters={"city_id": city.id, "pollutant": args.pollutant.upper(), "grid_resolution": 500},
            )
            db.add(ds_job)
            db.commit()
            db.refresh(ds_job)
            ds_id = ds_job.id
            db.close()
            execute_downscaling_job(ds_id)
            db = SessionLocal()
            done_ds = db.get(ProcessingJob, ds_id)
            print("Downscaling job:", json.dumps({"id": done_ds.id, "status": done_ds.status, "error": done_ds.error_message, "parameters": done_ds.parameters}, indent=2, default=str))

        if not args.skip_10day:
            fcst10 = train_all_supported_pollutants_for_city(db, city_id=city.id)
            print("10-Day Forecasting suite:", json.dumps(fcst10, indent=2, default=str))
    finally:
        db.close()


if __name__ == "__main__":
    main()
