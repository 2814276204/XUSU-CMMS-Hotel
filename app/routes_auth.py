from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import (
    authenticate_user,
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.config import settings
from app.db import get_db
from app.ldap_auth import LDAPUnavailable
from app.models import User
from app.passwords import validate_password_for_email
from app.rate_limit import login_rate_limiter
from app.schemas import ChangePasswordRequest, LoginRequest, TokenResponse, UserSummary

router = APIRouter(prefix="/api/auth", tags=["认证"])


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    email = str(payload.email).strip().lower()
    client_host = request.client.host if request.client else "unknown"
    rate_key = f"{client_host}:{email}"
    window = settings.login_rate_window_seconds
    if login_rate_limiter.is_limited(rate_key, limit=settings.login_rate_limit, window_seconds=window):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="登录尝试过于频繁，请稍后再试",
        )
    try:
        user = authenticate_user(db, email, payload.password)
    except LDAPUnavailable:
        login_rate_limiter.record_failure(rate_key, window_seconds=window)
        raise HTTPException(status_code=503, detail="LDAP 服务暂时不可用") from None
    if user is None:
        login_rate_limiter.record_failure(rate_key, window_seconds=window)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="邮箱或密码错误",
            headers={"WWW-Authenticate": "Bearer"},
        )
    login_rate_limiter.reset(rate_key)
    return TokenResponse(
        access_token=create_access_token(user),
        user=UserSummary.model_validate(user),
        must_change_password=user.must_change_password,
    )


@router.get("/me", response_model=UserSummary)
def me(user: User = Depends(get_current_user)) -> UserSummary:
    return UserSummary.model_validate(user)


@router.post("/change-password", response_model=TokenResponse)
def change_password(
    payload: ChangePasswordRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> TokenResponse:
    if user.auth_provider != "local":
        raise HTTPException(status_code=409, detail="LDAP 用户密码由目录服务管理")
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="当前密码不正确")
    if payload.new_password == payload.current_password:
        raise HTTPException(status_code=422, detail="新密码不能与当前密码相同")
    try:
        validate_password_for_email(payload.new_password, user.email)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    user.token_version += 1
    db.commit()
    db.refresh(user)
    return TokenResponse(
        access_token=create_access_token(user),
        user=UserSummary.model_validate(user),
        must_change_password=False,
    )

