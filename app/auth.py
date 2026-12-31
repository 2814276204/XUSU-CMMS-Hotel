from datetime import datetime, timedelta, timezone
import logging

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.ldap_auth import LDAPUnavailable, authenticate_ldap
from app.models import User

logger = logging.getLogger(__name__)
password_hash = PasswordHash.recommended()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")
PASSWORD_CHANGE_ALLOWED_PATHS = {"/api/auth/me", "/api/auth/change-password"}


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, stored_hash: str | None) -> bool:
    return bool(stored_hash) and password_hash.verify(password, stored_hash)


def create_access_token(user: User) -> str:
    if len(settings.jwt_secret_key) < 32:
        raise RuntimeError("JWT_SECRET_KEY must contain at least 32 characters")
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user.id,
        "tv": user.token_version,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm="HS256")


def authenticate_user(db: Session, email: str, password: str) -> User | None:
    normalized_email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is not None and not user.is_active:
        return None
    if user is not None and user.auth_provider == "local":
        return user if verify_password(password, user.password_hash) else None
    if not settings.ldap_enabled:
        return None

    try:
        identity = authenticate_ldap(normalized_email, password)
    except LDAPUnavailable:
        logger.exception("LDAP authentication unavailable")
        raise
    if identity is None:
        return None
    if user is not None and user.auth_provider != "ldap":
        return None
    if user is None:
        user = User(
            email=identity["email"],
            display_name=identity["display_name"],
            auth_provider="ldap",
            role="requester",
            is_active=True,
        )
        db.add(user)
    else:
        user.display_name = identity["display_name"]
    db.commit()
    db.refresh(user)
    return user


def get_current_user(
    request: Request,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="登录状态无效或已过期",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if len(settings.jwt_secret_key) < 32:
        raise HTTPException(status_code=503, detail="JWT_SECRET_KEY 配置无效")
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=["HS256"])
        user_id = payload.get("sub")
        token_version = payload.get("tv", 0)
        if not isinstance(user_id, str) or not isinstance(token_version, int):
            raise unauthorized
    except JWTError:
        raise unauthorized from None
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise unauthorized
    if token_version != user.token_version:
        raise unauthorized
    if user.must_change_password and request.url.path not in PASSWORD_CHANGE_ALLOWED_PATHS:
        raise HTTPException(status_code=403, detail="请先修改初始密码")
    return user


def require_roles(*roles: str):
    def role_dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="没有执行此操作的权限")
        return user

    return role_dependency

