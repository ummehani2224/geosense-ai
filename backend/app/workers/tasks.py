from app.services.jobs import (
    execute_downscaling_job,
    execute_ingestion_job,
    execute_training_job,
)
from app.workers.celery_app import celery_app


@celery_app.task(name="geosense.train_models")
def train_models_task(job_id: int) -> None:
    execute_training_job(job_id)


@celery_app.task(name="geosense.run_downscaling")
def run_downscaling_task(job_id: int) -> None:
    execute_downscaling_job(job_id)


@celery_app.task(name="geosense.run_ingestion")
def run_ingestion_task(job_id: int) -> None:
    execute_ingestion_job(job_id)
