from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.cache import cache_service
from app.core.config import get_settings
from app.core.database import check_database_health, get_db
from app.models import DataSource, MLModel, Observation, ProcessingJob, User, UserRole
from app.schemas.auth import UserResponse, UserRoleUpdateRequest

router = APIRouter(prefix="/system", tags=["System & Administration"])


@router.get("/health")
def system_health() -> dict[str, Any]:
    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "demo_mode": settings.DEMO_MODE,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/readiness")
def system_readiness(db: Session = Depends(get_db)) -> dict[str, Any]:
    db_health = check_database_health()
    redis_ok = cache_service.is_redis_healthy()
    model_count = int(db.scalar(select(func.count(MLModel.id)).where(MLModel.status == "ready")) or 0)
    obs_count = int(db.scalar(select(func.count(Observation.id))) or 0)
    latest_obs = db.scalar(select(func.max(Observation.observed_at)))

    ready = bool(db_health.get("connected"))
    return {
        "ready": ready,
        "database": db_health,
        "cache": {
            "backend": cache_service.backend_name,
            "redis_connected": redis_ok,
        },
        "ml_models": {
            "ready_count": model_count,
            "status": "available" if model_count > 0 else "model_not_trained",
        },
        "data_freshness": {
            "observation_count": obs_count,
            "latest_observed_at": latest_obs.isoformat() if latest_obs else None,
            "status": "available" if obs_count > 0 else "no_data",
        },
    }


@router.get("/data-sources")
def list_data_sources(db: Session = Depends(get_db)) -> dict[str, Any]:
    sources = db.scalars(select(DataSource).order_by(DataSource.id.asc())).all()
    return {
        "items": [
            {
                "id": s.id,
                "provider": s.provider,
                "dataset_name": s.dataset_name,
                "license": s.license,
                "attribution": s.attribution,
                "last_successful_sync": s.last_successful_sync.isoformat() if s.last_successful_sync else None,
                "status": s.status,
            }
            for s in sources
        ]
    }


@router.get("/configuration-status")
def configuration_status() -> dict[str, Any]:
    """Never reveals secret values; reports configured/not_configured state."""
    return get_settings().get_configuration_status()


@router.get("/users", response_model=list[UserResponse])
def admin_list_users(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.ADMIN)),
) -> list[UserResponse]:
    users = db.scalars(select(User).order_by(User.id.asc())).all()
    return [UserResponse.model_validate(u) for u in users]


@router.patch("/users/{user_id}", response_model=UserResponse)
def admin_update_user(
    user_id: int,
    payload: UserRoleUpdateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.ADMIN)),
) -> UserResponse:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    if payload.role is not None:
        user.role = payload.role
    if payload.is_active is not None:
        user.is_active = payload.is_active
    db.commit()
    db.refresh(user)
    return UserResponse.model_validate(user)


@router.get("/jobs")
def admin_list_jobs(
    limit: int = 50,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    jobs = db.scalars(select(ProcessingJob).order_by(ProcessingJob.created_at.desc()).limit(min(limit, 200))).all()
    return {
        "items": [
            {
                "id": j.id,
                "job_type": j.job_type,
                "status": j.status,
                "progress": j.progress,
                "parameters": j.parameters,
                "error_message": j.error_message,
                "created_at": j.created_at.isoformat(),
                "completed_at": j.completed_at.isoformat() if j.completed_at else None,
            }
            for j in jobs
        ]
    }


@router.post("/cache/flush")
def admin_flush_cache(
    _: User = Depends(require_roles(UserRole.ADMIN, UserRole.ANALYST)),
) -> dict[str, Any]:
    deleted = cache_service.flush_all()
    return {"status": "flushed", "deleted_keys": deleted, "backend": cache_service.backend_name}
