import asyncio
import json
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.database import SessionLocal, get_db
from app.core.storage import read_validated_upload
from app.integrations.cpcb_importer import import_cpcb_csv_bytes
from app.models import City, JobStatus, ProcessingJob, User, UserRole
from app.schemas.ml_ops import IngestionJobRequest, ProcessingJobResponse, TrainingJobRequest
from app.services.jobs import execute_ingestion_job, execute_training_job

router = APIRouter(tags=["Background Processing & Ingestion"])


@router.post("/ingestion/jobs", response_model=ProcessingJobResponse, status_code=status.HTTP_202_ACCEPTED)
def create_ingestion_job(
    payload: IngestionJobRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.ADMIN, UserRole.RESEARCHER, UserRole.ANALYST)),
) -> ProcessingJobResponse:
    if not db.get(City, payload.city_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="City not found.")
    job = ProcessingJob(
        job_type=f"ingestion_{payload.provider}",
        status=JobStatus.PENDING.value,
        progress=0,
        parameters=payload.model_dump(),
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    background_tasks.add_task(execute_ingestion_job, job.id)
    return ProcessingJobResponse.model_validate(job)


@router.post("/ingestion/cpcb/upload")
async def upload_cpcb_csv(
    city_id: int = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.ADMIN, UserRole.RESEARCHER, UserRole.ANALYST)),
) -> dict[str, Any]:
    raw_bytes = await read_validated_upload(file, allowed_extensions={".csv"})
    try:
        return import_cpcb_csv_bytes(db, raw_bytes, city_id=city_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/training/jobs", response_model=ProcessingJobResponse, status_code=status.HTTP_202_ACCEPTED)
def create_training_job(
    payload: TrainingJobRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.ADMIN, UserRole.RESEARCHER)),
) -> ProcessingJobResponse:
    if not db.get(City, payload.city_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="City not found.")
    job = ProcessingJob(
        job_type="ml_training",
        status=JobStatus.PENDING.value,
        progress=0,
        parameters=payload.model_dump(),
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    background_tasks.add_task(execute_training_job, job.id)
    return ProcessingJobResponse.model_validate(job)


@router.get("/jobs/{job_id}", response_model=ProcessingJobResponse)
def get_job(job_id: int, db: Session = Depends(get_db)) -> ProcessingJobResponse:
    job = db.get(ProcessingJob, job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Processing job not found.")
    return ProcessingJobResponse.model_validate(job)


@router.get("/jobs/{job_id}/events")
async def stream_job_events(job_id: int) -> StreamingResponse:
    """Server-Sent Events (SSE) stream emitting job progress until terminal state."""

    async def event_generator():
        for _ in range(60):
            db = SessionLocal()
            try:
                job = db.get(ProcessingJob, job_id)
                if not job:
                    yield f"event: error\ndata: {json.dumps({'error': 'Job not found'})}\n\n"
                    return
                payload = {
                    "id": job.id,
                    "job_type": job.job_type,
                    "status": job.status,
                    "progress": job.progress,
                    "error_message": job.error_message,
                    "parameters": job.parameters,
                }
                yield f"data: {json.dumps(payload, default=str)}\n\n"
                if job.status in {JobStatus.COMPLETED.value, JobStatus.FAILED.value, JobStatus.CANCELLED.value}:
                    return
            finally:
                db.close()
            await asyncio.sleep(0.5)

    return StreamingResponse(event_generator(), media_type="text/event-stream")
