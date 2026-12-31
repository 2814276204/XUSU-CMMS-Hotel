from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import get_current_user, hash_password
from app.db import get_db
from app.models import User
from app.passwords import validate_password_for_email
from app.schemas import (
    PasswordReset,
    UserCreate,
    UserRole,
    UserRoleUpdate,
    UserSummary,
    UserUpdate,
)
from app.services import validate_department

router = APIRouter(prefix="/api/users", tags=["用户"])


def _require_admin(user: User) -> None:
    if user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="只有管理员可以管理用户")


def _enum_value(value: object) -> object:
    return value.value if hasattr(value, "value") else value


def _ensure_admin_safety(db: Session, target: User, *, new_role: str | None = None, new_active: bool | None = None) -> None:
    role = new_role if new_role is not None else target.role
    active = new_active if new_active is not None else target.is_active
    if target.role == UserRole.ADMIN and target.is_active and (role != UserRole.ADMIN or not active):
        active_admins = db.scalar(
            select(func.count())
            .select_from(User)
            .where(User.role == UserRole.ADMIN, User.is_active.is_(True))
        )
        if active_admins <= 1:
            raise HTTPException(status_code=409, detail="系统至少需要保留一名有效管理员")


@router.get("", response_model=list[UserSummary])
def list_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[User]:
    _require_admin(current_user)
    return list(db.scalars(select(User).order_by(User.display_name, User.email)))


@router.get("/assignable", response_model=list[UserSummary])
def list_assignable_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[User]:
    if current_user.role not in {
        UserRole.ADMIN,
        UserRole.ENGINEERING_MANAGER,
        UserRole.TECHNICIAN,
    }:
        raise HTTPException(status_code=403, detail="没有查看负责人列表的权限")
    return list(
        db.scalars(
            select(User)
            .where(
                User.is_active.is_(True),
                User.role.in_([UserRole.ADMIN, UserRole.ENGINEERING_MANAGER, UserRole.TECHNICIAN]),
            )
            .order_by(User.display_name, User.email)
        )
    )


@router.post("", response_model=UserSummary, status_code=status.HTTP_201_CREATED)
def create_local_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> User:
    _require_admin(current_user)
    email = str(payload.email).strip().lower()
    display_name = payload.display_name.strip()
    if not display_name:
        raise HTTPException(status_code=422, detail="姓名不能为空")
    if db.scalar(select(User).where(User.email == email)) is not None:
        raise HTTPException(status_code=409, detail="该邮箱已存在")
    try:
        validate_password_for_email(payload.password, email)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    validate_department(db, payload.department_id)
    user = User(
        email=email,
        display_name=display_name,
        password_hash=hash_password(payload.password),
        auth_provider="local",
        role=_enum_value(payload.role),
        is_active=True,
        must_change_password=True,
        department_id=payload.department_id,
        phone=payload.phone.strip() if payload.phone else None,
        job_title=payload.job_title.strip() if payload.job_title else None,
        is_on_duty=payload.is_on_duty,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.patch("/{user_id}", response_model=UserSummary)
def update_user(
    user_id: str,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> User:
    _require_admin(current_user)
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="没有提供可更新的字段")
    new_role = _enum_value(changes["role"]) if "role" in changes else None
    new_active = changes.get("is_active")
    if user.id == current_user.id and new_role is not None and new_role != UserRole.ADMIN:
        raise HTTPException(status_code=409, detail="不能移除自己的管理员角色")
    if user.id == current_user.id and new_active is False:
        raise HTTPException(status_code=409, detail="不能停用自己的账号")
    _ensure_admin_safety(db, user, new_role=new_role, new_active=new_active)

    if "display_name" in changes:
        display_name = changes["display_name"].strip()
        if not display_name:
            raise HTTPException(status_code=422, detail="姓名不能为空")
        changes["display_name"] = display_name
    if "role" in changes:
        changes["role"] = new_role
    if "department_id" in changes:
        validate_department(db, changes["department_id"])
    if "phone" in changes:
        changes["phone"] = changes["phone"].strip() if changes["phone"] else None
    if "job_title" in changes:
        changes["job_title"] = changes["job_title"].strip() if changes["job_title"] else None
    for field, value in changes.items():
        setattr(user, field, value)
    db.commit()
    db.refresh(user)
    return user


@router.post("/{user_id}/reset-password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(
    user_id: str,
    payload: PasswordReset,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    _require_admin(current_user)
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    if user.auth_provider != "local":
        raise HTTPException(status_code=409, detail="LDAP 用户密码由目录服务管理")
    try:
        validate_password_for_email(payload.password, user.email)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    user.password_hash = hash_password(payload.password)
    user.must_change_password = True
    user.token_version += 1
    db.commit()


@router.patch("/{user_id}/role", response_model=UserSummary)
def update_user_role(
    user_id: str,
    payload: UserRoleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> User:
    _require_admin(current_user)
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    if user.id == current_user.id and payload.role != UserRole.ADMIN:
        raise HTTPException(status_code=409, detail="不能移除自己的管理员角色")
    _ensure_admin_safety(db, user, new_role=_enum_value(payload.role))
    user.role = _enum_value(payload.role)
    db.commit()
    db.refresh(user)
    return user

