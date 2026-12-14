from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
import jwt
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import enforce_rate_limit
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_csrf_token,
    hash_password,
    is_jti_revoked,
    revoke_jti,
    verify_password,
)
from app.models import User, UserRole
from app.schemas.auth import (
    AuthTokenResponse,
    RefreshTokenRequest,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _set_auth_cookies(response: Response, access_token: str, refresh_token: str, csrf_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key="geosense_access_token",
        value=access_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )
    response.set_cookie(
        key="geosense_refresh_token",
        value=refresh_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
    )
    response.set_cookie(
        key="geosense_csrf_token",
        value=csrf_token,
        httponly=False,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
    )


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: UserRegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    enforce_rate_limit(request, scope="auth_register", limit=30)
    existing = db.scalar(select(User).where(func.lower(User.email) == payload.email.lower()))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )

    # Prevent unauthenticated self-elevation to administrator unless DB has zero users
    user_count = db.scalar(select(func.count(User.id))) or 0
    assigned_role = payload.role
    if assigned_role == UserRole.ADMIN.value and user_count > 0:
        assigned_role = UserRole.VIEWER.value

    user = User(
        name=payload.name.strip(),
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        role=assigned_role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    access_token, _, _ = create_access_token(user.id, user.role)
    refresh_token, _, _ = create_refresh_token(user.id, user.role)
    csrf_token = generate_csrf_token()
    _set_auth_cookies(response, access_token, refresh_token, csrf_token)

    settings = get_settings()
    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in_seconds=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        csrf_token=csrf_token,
        user=UserResponse.model_validate(user),
    )


@router.post("/login", response_model=AuthTokenResponse)
def login(
    payload: UserLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    enforce_rate_limit(request, scope="auth_login", limit=40)
    user = db.scalar(select(User).where(func.lower(User.email) == payload.email.lower()))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This user account has been deactivated.",
        )

    access_token, _, _ = create_access_token(user.id, user.role)
    refresh_token, _, _ = create_refresh_token(user.id, user.role)
    csrf_token = generate_csrf_token()
    _set_auth_cookies(response, access_token, refresh_token, csrf_token)

    settings = get_settings()
    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in_seconds=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        csrf_token=csrf_token,
        user=UserResponse.model_validate(user),
    )


@router.post("/refresh", response_model=AuthTokenResponse)
def refresh_tokens(
    response: Response,
    payload: RefreshTokenRequest | None = None,
    refresh_cookie: str | None = Cookie(default=None, alias="geosense_refresh_token"),
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    raw_token = (payload.refresh_token if payload else None) or refresh_cookie
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token missing.",
        )

    try:
        decoded = decode_token(raw_token)
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token.",
        ) from exc

    jti = str(decoded.get("jti", ""))
    if decoded.get("type") != "refresh" or is_jti_revoked(jti):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has been revoked or is invalid.",
        )

    user = db.get(User, int(decoded["sub"]))
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account unavailable.")

    revoke_jti(jti)
    access_token, _, _ = create_access_token(user.id, user.role)
    new_refresh_token, _, _ = create_refresh_token(user.id, user.role)
    csrf_token = generate_csrf_token()
    _set_auth_cookies(response, access_token, new_refresh_token, csrf_token)

    settings = get_settings()
    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=new_refresh_token,
        expires_in_seconds=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        csrf_token=csrf_token,
        user=UserResponse.model_validate(user),
    )


@router.post("/logout")
def logout(
    response: Response,
    request: Request,
    refresh_cookie: str | None = Cookie(default=None, alias="geosense_refresh_token"),
    access_cookie: str | None = Cookie(default=None, alias="geosense_access_token"),
) -> dict[str, str]:
    auth_header = request.headers.get("Authorization", "")
    bearer = auth_header.removeprefix("Bearer ").strip() if auth_header.startswith("Bearer ") else None
    for tok in [bearer, access_cookie, refresh_cookie]:
        if tok:
            try:
                decoded = decode_token(tok)
                if decoded.get("jti"):
                    revoke_jti(str(decoded["jti"]))
            except jwt.InvalidTokenError:
                pass
    response.delete_cookie("geosense_access_token")
    response.delete_cookie("geosense_refresh_token")
    response.delete_cookie("geosense_csrf_token")
    return {"status": "logged_out"}


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)
