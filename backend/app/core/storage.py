from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from app.core.config import get_settings


ALLOWED_UPLOAD_EXTENSIONS = {".csv", ".geojson", ".json", ".tif", ".tiff"}


def safe_resolve_path(base_dir: Path, relative_path: str) -> Path:
    """Resolve a path strictly inside base_dir, preventing path traversal."""
    base = base_dir.resolve()
    candidate = (base / relative_path).resolve()
    try:
        candidate.relative_to(base)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access outside permitted storage boundary is forbidden.",
        ) from exc
    return candidate


async def read_validated_upload(
    file: UploadFile,
    allowed_extensions: set[str] | None = None,
    max_mb: int | None = None,
) -> bytes:
    settings = get_settings()
    exts = allowed_extensions or ALLOWED_UPLOAD_EXTENSIONS
    limit_bytes = (max_mb or settings.MAX_UPLOAD_MB) * 1024 * 1024
    filename = file.filename or ""
    suffix = Path(filename).suffix.lower()
    if suffix not in exts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{suffix}'. Allowed: {', '.join(sorted(exts))}.",
        )
    content = await file.read()
    if len(content) > limit_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Uploaded file exceeds maximum allowed size of {max_mb or settings.MAX_UPLOAD_MB} MB.",
        )
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    return content
