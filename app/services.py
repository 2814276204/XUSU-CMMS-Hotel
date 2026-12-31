from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import smtplib
from email.message import EmailMessage
import uuid

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    Category,
    Department,
    Notification,
    SlaPolicy,
    User,
    WorkOrder,
    WorkOrderComment,
    WorkOrderEvent,
    as_utc,
    utc_now,
)

MANAGER_ROLES = {"admin", "engineering_manager"}
STAFF_ROLES = {"admin", "engineering_manager", "technician"}
ALL_ROLES = {"admin", "engineering_manager", "technician", "requester", "department_manager"}
DEPARTMENT_MANAGER_VIEW_ROLES = {"department_manager"}

ALLOWED_UPLOAD_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/heic",
    "image/heif",
    "application/pdf",
    "text/plain",
}

ALLOWED_UPLOAD_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".pdf", ".txt"}
EXTENSION_CONTENT_TYPES = {
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".png": {"image/png"},
    ".webp": {"image/webp"},
    ".heic": {"image/heic", "image/heif"},
    ".heif": {"image/heic", "image/heif"},
    ".pdf": {"application/pdf"},
    ".txt": {"text/plain"},
}
HEIF_BRANDS = {
    b"heic": "image/heic",
    b"heix": "image/heic",
    b"hevc": "image/heic",
    b"hevx": "image/heic",
    b"hevm": "image/heic",
    b"hevs": "image/heic",
    b"mif1": "image/heif",
    b"msf1": "image/heif",
}


def _looks_like_text(content: bytes) -> bool:
    if b"\x00" in content:
        return False
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            decoded = content.decode(encoding)
        except UnicodeDecodeError:
            continue
        if all(character in "\t\n\r" or character.isprintable() for character in decoded):
            return True
    return False


def detect_upload_type(content: bytes) -> str | None:
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    if content.startswith(b"%PDF-"):
        return "application/pdf"
    if len(content) >= 12 and content[4:8] == b"ftyp":
        brand = content[8:12]
        if brand in HEIF_BRANDS:
            return HEIF_BRANDS[brand]
    if _looks_like_text(content):
        return "text/plain"
    return None


def can_manage_work_orders(user: User) -> bool:
    return user.role in STAFF_ROLES


def can_manage_config(user: User) -> bool:
    return user.role in MANAGER_ROLES


def can_assign(user: User) -> bool:
    return user.role in {"admin", "engineering_manager", "technician"}


def can_view_work_order(user: User, work_order: WorkOrder) -> bool:
    if user.role in STAFF_ROLES or user.role == "admin":
        return True
    if work_order.creator_id == user.id:
        return True
    if user.role == "department_manager" and user.department_id:
        return work_order.reporter_department_id == user.department_id
    return False


def can_view_internal_comments(user: User) -> bool:
    return user.role in STAFF_ROLES


def validate_assignee(db: Session, assignee_id: str | None) -> User | None:
    if assignee_id is None:
        return None
    assignee = db.get(User, assignee_id)
    if (
        assignee is None
        or not assignee.is_active
        or assignee.role not in {"admin", "engineering_manager", "technician"}
    ):
        raise HTTPException(status_code=422, detail="负责人必须是有效的主管、管理员或技术员")
    return assignee


def validate_department(db: Session, department_id: str | None) -> Department | None:
    if department_id is None:
        return None
    department = db.get(Department, department_id)
    if department is None or not department.is_active:
        raise HTTPException(status_code=422, detail="部门不存在或已停用")
    return department


def validate_category(db: Session, category_id: str | None, property_id: str | None) -> Category | None:
    if category_id is None:
        return None
    category = db.get(Category, category_id)
    if category is None or not category.is_active:
        raise HTTPException(status_code=422, detail="维修类别不存在或已停用")
    if property_id and category.property_id and category.property_id != property_id:
        raise HTTPException(status_code=422, detail="维修类别不属于当前物业")
    return category


def resolve_sla_policy(
    db: Session,
    *,
    property_id: str | None,
    priority: str,
    category_id: str | None,
) -> SlaPolicy | None:
    query = select(SlaPolicy).where(SlaPolicy.is_active.is_(True))
    if property_id is not None:
        query = query.where(
            (SlaPolicy.property_id == property_id) | (SlaPolicy.property_id.is_(None))
        )
    policies = list(db.scalars(query))
    if not policies:
        return None

    best: SlaPolicy | None = None
    best_score = -1
    for policy in policies:
        if policy.category_id is not None and policy.category_id != category_id:
            continue
        if policy.priority is not None and policy.priority != priority:
            continue
        score = 0
        if policy.category_id is not None:
            score += 10
        if policy.priority is not None:
            score += 2
        if policy.category_id is None and policy.priority is None:
            score = 0
        specificity = (1 if policy.category_id else 0, 1 if policy.priority else 0)
        if best is None:
            best = policy
            best_score = score
        else:
            best_specificity = (
                1 if best.category_id else 0,
                1 if best.priority else 0,
            )
            if (score, specificity) > (best_score, best_specificity):
                best = policy
                best_score = score
    return best


def apply_sla(
    db: Session,
    work_order: WorkOrder,
    *,
    created_at: datetime | None = None,
) -> None:
    base = as_utc(created_at or work_order.created_at or utc_now())
    property_id = work_order.property_id
    if property_id is None:
        from app.models import Property

        property_ = db.scalar(select(Property).order_by(Property.created_at).limit(1))
        property_id = property_.id if property_ is not None else None
        work_order.property_id = property_id

    policy = resolve_sla_policy(
        db,
        property_id=property_id,
        priority=work_order.priority,
        category_id=work_order.category_id,
    )
    if policy is None:
        return
    work_order.sla_policy_id = policy.id
    work_order.response_due_at = base + timedelta(minutes=policy.response_minutes)
    work_order.resolution_due_at = base + timedelta(minutes=policy.resolution_minutes)


def record_event(
    db: Session,
    work_order: WorkOrder,
    actor: User | None,
    event_type: str,
    *,
    from_value: str | None = None,
    to_value: str | None = None,
    note: str | None = None,
) -> WorkOrderEvent:
    event = WorkOrderEvent(
        work_order_id=work_order.id,
        actor_id=actor.id if actor is not None else None,
        event_type=event_type,
        from_value=from_value,
        to_value=to_value,
        note=note,
    )
    db.add(event)
    return event


def record_comment(
    db: Session,
    work_order: WorkOrder,
    author: User | None,
    content: str,
    *,
    is_internal: bool = False,
) -> WorkOrderComment:
    comment = WorkOrderComment(
        work_order_id=work_order.id,
        author_id=author.id if author is not None else None,
        content=content.strip(),
        is_internal=is_internal,
    )
    db.add(comment)
    return comment


def notify_order(
    db: Session,
    work_order: WorkOrder,
    *,
    template: str,
    user_ids: list[str | None],
) -> None:
    if not settings.smtp_enabled:
        return
    seen: set[str] = set()
    for user_id in user_ids:
        if not user_id or user_id in seen:
            continue
        seen.add(user_id)
        user = db.get(User, user_id)
        if user is None or not user.is_active or not user.email:
            continue
        db.add(
            Notification(
                user_id=user_id,
                work_order_id=work_order.id,
                channel="email",
                template=template,
                status="pending",
            )
        )


def deliver_pending_notifications(limit: int = 20) -> None:
    if not settings.smtp_enabled or not settings.smtp_host:
        return
    from app.db import SessionLocal

    with SessionLocal() as db:
        notifications = list(
            db.scalars(
                select(Notification)
                .where(Notification.status == "pending", Notification.channel == "email")
                .order_by(Notification.created_at)
                .limit(limit)
            )
        )
        for notification in notifications:
            user = db.get(User, notification.user_id)
            if user is None or not user.is_active:
                notification.status = "failed"
                notification.error = "用户不存在或已停用"
                continue
            work_order = (
                db.get(WorkOrder, notification.work_order_id)
                if notification.work_order_id
                else None
            )
            subject, body = _render_template(notification.template, work_order)
            try:
                _send_email(user.email, subject, body)
            except Exception as exc:  # noqa: BLE001
                notification.status = "failed"
                notification.error = str(exc)[:2000]
            else:
                notification.status = "sent"
                notification.sent_at = utc_now()
        db.commit()


def _render_template(template: str, work_order: WorkOrder | None) -> tuple[str, str]:
    if work_order is None:
        return "工单系统通知", "工单已更新"
    location = " ".join(
        part for part in [work_order.building, work_order.floor, work_order.room_no] if part
    )
    lines = [
        f"工单号：{work_order.number}",
        f"标题：{work_order.title}",
        f"优先级：{work_order.priority}",
        f"状态：{work_order.status}",
        f"位置：{location or '-'}",
    ]
    subject_map = {
        "created": "新工单已创建",
        "assigned": "工单已指派",
        "status_changed": "工单状态已更新",
        "commented": "工单有新评论",
        "sla_overdue": "工单已超时",
        "auto_closed": "工单已自动关闭",
    }
    subject = f"[{work_order.number}] {subject_map.get(template, '工单通知')}"
    return subject, "\n".join(lines)


def _send_email(to_email: str, subject: str, body: str) -> None:
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.smtp_from or settings.smtp_username
    message["To"] = to_email
    message.set_content(body)
    if settings.smtp_use_ssl:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=10) as server:
            if settings.smtp_username:
                server.login(settings.smtp_username, settings.smtp_password)
            server.send_message(message)
    else:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
            if settings.smtp_use_tls:
                server.starttls()
            if settings.smtp_username:
                server.login(settings.smtp_username, settings.smtp_password)
            server.send_message(message)


def auto_close_completed_orders(db: Session) -> int:
    cutoff = utc_now() - timedelta(hours=settings.auto_close_hours)
    orders = list(
        db.scalars(
            select(WorkOrder).where(
                WorkOrder.deleted_at.is_(None),
                WorkOrder.status == "completed",
                WorkOrder.completed_at.is_not(None),
                WorkOrder.completed_at <= cutoff,
            )
        )
    )
    count = 0
    for order in orders:
        now = utc_now()
        order.status = "closed"
        order.closed_at = now
        order.updated_at = now
        record_event(
            db,
            order,
            None,
            "status_changed",
            from_value="completed",
            to_value="closed",
            note=f"完成超过 {settings.auto_close_hours} 小时自动关闭",
        )
        count += 1
    if count:
        db.commit()
    return count


def save_upload(filename: str, content_type: str, content: bytes) -> tuple[str, str, int, str]:
    suffix = Path(filename).suffix.lower()
    if content_type not in ALLOWED_UPLOAD_TYPES or suffix not in ALLOWED_UPLOAD_EXTENSIONS:
        raise HTTPException(status_code=422, detail="仅支持 JPG/PNG/WebP/HEIC 图片、PDF 或 TXT 附件")
    if not content:
        raise HTTPException(status_code=422, detail="附件内容为空")
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"附件大小不能超过 {settings.max_upload_bytes // (1024 * 1024)} MB",
        )
    detected_type = detect_upload_type(content)
    if detected_type is None or detected_type not in EXTENSION_CONTENT_TYPES[suffix]:
        raise HTTPException(status_code=422, detail="附件内容与文件类型不匹配")
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    storage_name = f"{uuid.uuid4().hex}{suffix}"
    (upload_dir / storage_name).write_bytes(content)
    return storage_name, suffix, len(content), detected_type


def delete_upload(storage_key: str) -> None:
    try:
        (Path(settings.upload_dir) / storage_key).unlink(missing_ok=True)
    except OSError:
        pass


def ensure_upload_dir() -> None:
    Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
    os.chmod(settings.upload_dir, 0o750)
