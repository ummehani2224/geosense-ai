from collections.abc import Callable

from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_token, is_jti_revoked
from app.models import User, UserRole

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    access_cookie: str | None = Cookie(default=None, alias="geosense_access_token"),
    csrf_cookie: str | None = Cookie(default=None, alias="geosense_csrf_token"),
    x_csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
    db: Session = Depends(get_db),
) -> User:
    token: str | None = None
    used_cookie = False
    if credentials and credentials.credentials:
        token = credentials.credentials
    elif access_cookie:
        token = access_cookie
        used_cookie = True

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
        )

    if used_cookie and request.method not in {"GET", "HEAD", "OPTIONS"}:
        if not csrf_cookie or not x_csrf_token or csrf_cookie != x_csrf_token:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CSRF validation failed for cookie-authenticated state-changing request.",
            )

    try:
        payload = decode_token(token)
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token has expired.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        ) from exc

    if payload.get("type") != "access" or is_jti_revoked(str(payload.get("jti", ""))):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token is invalid or has been revoked.",
        )

    user_id = payload.get("sub")
    user = db.get(User, int(user_id)) if user_id is not None else None
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive.",
        )
    return user


def get_optional_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    access_cookie: str | None = Cookie(default=None, alias="geosense_access_token"),
    db: Session = Depends(get_db),
) -> User | None:
    try:
        return get_current_user(
            request=request,
            credentials=credentials,
            access_cookie=access_cookie,
            csrf_cookie=None,
            x_csrf_token=None,
            db=db,
        )
    except HTTPException:
        return None


def require_roles(*allowed_roles: UserRole | str) -> Callable[[User], User]:
    allowed = {r.value if isinstance(r, UserRole) else r for r in allowed_roles}

    def _checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required role: {', '.join(sorted(allowed))}.",
            )
        return user

    return _checker
