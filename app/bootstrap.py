import os
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import hash_password
from app.db import SessionLocal
from app.models import Category, Department, Property, Room, SlaPolicy, User
from app.passwords import validate_password_for_email


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}

DEFAULT_DEPARTMENTS = [
    ("工程部", "engineering", "engineering", 10),
    ("客房部", "housekeeping", "housekeeping", 20),
    ("前厅部", "front_office", "front_office", 30),
    ("餐饮部", "fnb", "fnb", 40),
    ("安保部", "security", "security", 50),
]

DEFAULT_CATEGORIES = [
    ("客房设施", "medium", "engineering", 10),
    ("空调暖通", "high", "engineering", 20),
    ("给排水", "high", "engineering", 30),
    ("电气照明", "medium", "engineering", 40),
    ("门锁钥匙", "urgent", "engineering", 50),
    ("卫浴设施", "medium", "engineering", 60),
    ("网络电视", "low", "engineering", 70),
    ("公共区域", "medium", "engineering", 80),
    ("消防安全", "urgent", "engineering", 90),
    ("家政清洁", "low", "housekeeping", 100),
    ("其他", "medium", "engineering", 110),
]

DEFAULT_SLA_POLICIES = [
    ("紧急工单 SLA", "urgent", 5, 30, "engineering_manager"),
    ("高优先级 SLA", "high", 15, 120, "engineering_manager"),
    ("中优先级 SLA", "medium", 30, 480, "engineering_manager"),
    ("低优先级 SLA", "low", 60, 1440, "engineering_manager"),
    ("默认 SLA", None, 30, 480, "engineering_manager"),
]

DEFAULT_ROOM_NUMBERS = ["101", "102", "103", "104", "105", "201", "202", "203", "204", "205"]


def seed_defaults(db: Session) -> Property:
    property_ = db.scalar(select(Property).order_by(Property.created_at).limit(1))
    if property_ is None:
        property_name = os.getenv("BOOTSTRAP_PROPERTY_NAME", "示例酒店").strip() or "示例酒店"
        property_code = os.getenv("BOOTSTRAP_PROPERTY_CODE", "HOTEL-001").strip() or "HOTEL-001"
        property_ = Property(name=property_name, code=property_code)
        db.add(property_)
        db.flush()

    departments = {
        dept.code: dept
        for dept in db.scalars(select(Department).where(Department.property_id == property_.id))
    }
    for name, code, kind, sort_order in DEFAULT_DEPARTMENTS:
        if code not in departments:
            dept = Department(
                property_id=property_.id,
                name=name,
                code=code,
                kind=kind,
                sort_order=sort_order,
            )
            db.add(dept)
            departments[code] = dept
    db.flush()

    categories = {
        category.name: category
        for category in db.scalars(select(Category).where(Category.property_id == property_.id))
    }
    for name, priority, team_code, sort_order in DEFAULT_CATEGORIES:
        if name not in categories:
            db.add(
                Category(
                    property_id=property_.id,
                    name=name,
                    default_priority=priority,
                    default_team_id=departments[team_code].id,
                    sort_order=sort_order,
                )
            )
    db.flush()

    existing_policies = {
        policy.name
        for policy in db.scalars(select(SlaPolicy).where(SlaPolicy.property_id == property_.id))
    }
    for name, priority, response_minutes, resolution_minutes, escalate_role in DEFAULT_SLA_POLICIES:
        if name not in existing_policies:
            db.add(
                SlaPolicy(
                    property_id=property_.id,
                    name=name,
                    priority=priority,
                    response_minutes=response_minutes,
                    resolution_minutes=resolution_minutes,
                    escalate_role=escalate_role,
                )
            )

    if _env_bool("BOOTSTRAP_SEED_SAMPLE_ROOMS", False):
        existing_rooms = {
            room.room_no
            for room in db.scalars(select(Room).where(Room.property_id == property_.id))
        }
        for room_no in DEFAULT_ROOM_NUMBERS:
            if room_no not in existing_rooms:
                db.add(
                    Room(
                        property_id=property_.id,
                        building="主楼",
                        floor=room_no[0],
                        room_no=room_no,
                        area_type="room",
                        qr_token=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{property_.code}:{room_no}")),
                    )
                )
    db.flush()
    return property_


def main() -> None:
    email = os.getenv("BOOTSTRAP_ADMIN_EMAIL", "").strip().lower()
    password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "")
    if not email or not password:
        raise RuntimeError("BOOTSTRAP_ADMIN_EMAIL and BOOTSTRAP_ADMIN_PASSWORD must be configured")
    try:
        validate_password_for_email(password, email)
    except ValueError as exc:
        raise RuntimeError(f"BOOTSTRAP_ADMIN_PASSWORD invalid: {exc}") from None

    with SessionLocal.begin() as db:
        seed_defaults(db)
        existing = db.scalar(select(User).where(User.email == email))
        if existing is not None:
            if existing.auth_provider != "local" or existing.role != "admin":
                raise RuntimeError("Bootstrap email already exists but is not a local administrator")
            return
        db.add(
            User(
                email=email,
                display_name="系统管理员",
                password_hash=hash_password(password),
                auth_provider="local",
                role="admin",
                is_active=True,
                must_change_password=True,
            )
        )


if __name__ == "__main__":
    main()

