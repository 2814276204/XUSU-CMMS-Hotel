import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class Property(Base):
    __tablename__ = "properties"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Shanghai")
    business_day_start_hour: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    app_title: Mapped[str | None] = mapped_column(String(100), nullable=True)
    login_subtitle: Mapped[str | None] = mapped_column(String(200), nullable=True)
    primary_color: Mapped[str | None] = mapped_column(String(16), nullable=True)
    logo_storage_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    favicon_storage_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class Department(Base):
    __tablename__ = "departments"
    __table_args__ = (UniqueConstraint("property_id", "code", name="uq_departments_property_code"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    property_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("properties.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False, default="other")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    property_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("properties.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    default_priority: Mapped[str | None] = mapped_column(String(16), nullable=True)
    default_team_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("departments.id", ondelete="SET NULL"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    default_team: Mapped[Department | None] = relationship(foreign_keys=[default_team_id])

    @property
    def default_team_name(self) -> str | None:
        return self.default_team.name if self.default_team is not None else None


class SlaPolicy(Base):
    __tablename__ = "sla_policies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    property_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("properties.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    priority: Mapped[str | None] = mapped_column(String(16), nullable=True)
    category_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True
    )
    response_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    resolution_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=480)
    escalate_role: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    category: Mapped[Category | None] = relationship(foreign_keys=[category_id])

    @property
    def category_name(self) -> str | None:
        return self.category.name if self.category is not None else None


class Room(Base):
    __tablename__ = "rooms"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    property_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("properties.id", ondelete="SET NULL"), nullable=True
    )
    building: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    floor: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    room_no: Mapped[str] = mapped_column(String(32), nullable=False)
    area_type: Mapped[str] = mapped_column(String(24), nullable=False, default="room")
    qr_token: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    room_status: Mapped[str] = mapped_column(String(16), nullable=False, default="saleable")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "role IN ('admin', 'engineering_manager', 'technician', 'requester', 'department_manager')",
            name="ck_users_role",
        ),
        CheckConstraint("auth_provider IN ('local', 'ldap')", name="ck_users_auth_provider"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(512), nullable=True)
    auth_provider: Mapped[str] = mapped_column(String(16), nullable=False)
    role: Mapped[str] = mapped_column(String(24), nullable=False, default="requester")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    department_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("departments.id", ondelete="SET NULL"), nullable=True
    )
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    job_title: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_on_duty: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    language: Mapped[str] = mapped_column(String(8), nullable=False, default="zh-CN")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    department: Mapped[Department | None] = relationship(foreign_keys=[department_id], lazy="joined")

    created_work_orders: Mapped[list["WorkOrder"]] = relationship(
        back_populates="creator",
        foreign_keys="WorkOrder.creator_id",
    )
    assigned_work_orders: Mapped[list["WorkOrder"]] = relationship(
        back_populates="assignee",
        foreign_keys="WorkOrder.assignee_id",
    )

    @property
    def department_name(self) -> str | None:
        return self.department.name if self.department is not None else None


class WorkOrder(Base):
    __tablename__ = "work_orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('open', 'in_progress', 'pending', 'completed', 'closed', 'canceled')",
            name="ck_work_orders_status",
        ),
        CheckConstraint(
            "priority IN ('low', 'medium', 'high', 'urgent')",
            name="ck_work_orders_priority",
        ),
        Index("ix_work_orders_creator_id", "creator_id"),
        Index("ix_work_orders_assignee_id", "assignee_id"),
        Index("ix_work_orders_status", "status"),
        Index("ix_work_orders_property_status_created", "property_id", "status", "created_at"),
        Index("ix_work_orders_room_no", "room_no"),
        Index("ix_work_orders_category_id", "category_id"),
        Index("ix_work_orders_resolution_due_at", "resolution_due_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    number: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="open")
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    creator_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    assignee_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    property_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("properties.id", ondelete="SET NULL"), nullable=True
    )
    building: Mapped[str | None] = mapped_column(String(32), nullable=True)
    floor: Mapped[str | None] = mapped_column(String(16), nullable=True)
    room_no: Mapped[str | None] = mapped_column(String(32), nullable=True)
    area_type: Mapped[str | None] = mapped_column(String(24), nullable=True)
    location_note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    category_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True
    )
    source: Mapped[str] = mapped_column(String(24), nullable=False, default="manual")
    reporter_department_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("departments.id", ondelete="SET NULL"), nullable=True
    )
    impact: Mapped[str] = mapped_column(String(16), nullable=False, default="none")
    room_status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    sla_policy_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("sla_policies.id", ondelete="SET NULL"), nullable=True
    )
    response_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolution_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    first_responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    reopen_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    acceptance_rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    acceptance_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_by_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )

    creator: Mapped[User] = relationship(
        back_populates="created_work_orders", foreign_keys=[creator_id], lazy="joined"
    )
    assignee: Mapped[User | None] = relationship(
        back_populates="assigned_work_orders", foreign_keys=[assignee_id], lazy="joined"
    )
    category: Mapped[Category | None] = relationship(foreign_keys=[category_id], lazy="joined")
    reporter_department: Mapped[Department | None] = relationship(
        foreign_keys=[reporter_department_id], lazy="joined"
    )
    hotel_property: Mapped[Property | None] = relationship(
        foreign_keys=[property_id], lazy="joined"
    )
    sla_policy: Mapped[SlaPolicy | None] = relationship(foreign_keys=[sla_policy_id], lazy="joined")

    @property
    def creator_name(self) -> str:
        return self.creator.display_name

    @property
    def assignee_name(self) -> str | None:
        return self.assignee.display_name if self.assignee is not None else None

    @property
    def category_name(self) -> str | None:
        return self.category.name if self.category is not None else None

    @property
    def property_name(self) -> str | None:
        return self.hotel_property.name if self.hotel_property is not None else None

    @property
    def reporter_department_name(self) -> str | None:
        return self.reporter_department.name if self.reporter_department is not None else None

    @property
    def is_response_overdue(self) -> bool:
        due = as_utc(self.response_due_at)
        if due is None or self.status == "canceled":
            return False
        responded = as_utc(self.first_responded_at)
        if responded is not None:
            return responded > due
        finished = as_utc(self.completed_at) or as_utc(self.closed_at)
        if finished is not None:
            return finished > due
        return utc_now() > due

    @property
    def is_resolution_overdue(self) -> bool:
        due = as_utc(self.resolution_due_at)
        if due is None or self.status == "canceled":
            return False
        finished = as_utc(self.completed_at) or as_utc(self.closed_at)
        if finished is not None:
            return finished > due
        return utc_now() > due


class WorkOrderComment(Base):
    __tablename__ = "work_order_comments"
    __table_args__ = (Index("ix_work_order_comments_work_order_id", "work_order_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    work_order_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("work_orders.id", ondelete="CASCADE"), nullable=False
    )
    author_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    is_internal: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    author: Mapped[User | None] = relationship(foreign_keys=[author_id], lazy="joined")

    @property
    def author_name(self) -> str:
        return self.author.display_name if self.author is not None else "系统"


class Attachment(Base):
    __tablename__ = "attachments"
    __table_args__ = (Index("ix_attachments_work_order_id", "work_order_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    work_order_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("work_orders.id", ondelete="CASCADE"), nullable=False
    )
    comment_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("work_order_comments.id", ondelete="SET NULL"), nullable=True
    )
    uploaded_by_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="other")
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    uploader: Mapped[User | None] = relationship(foreign_keys=[uploaded_by_id], lazy="joined")

    @property
    def uploaded_by_name(self) -> str:
        return self.uploader.display_name if self.uploader is not None else "系统"


class WorkOrderEvent(Base):
    __tablename__ = "work_order_events"
    __table_args__ = (Index("ix_work_order_events_work_order_id", "work_order_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    work_order_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("work_orders.id", ondelete="CASCADE"), nullable=False
    )
    actor_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    from_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    to_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    actor: Mapped[User | None] = relationship(foreign_keys=[actor_id], lazy="joined")

    @property
    def actor_name(self) -> str:
        return self.actor.display_name if self.actor is not None else "系统"


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_status", "status"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    work_order_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("work_orders.id", ondelete="SET NULL"), nullable=True
    )
    channel: Mapped[str] = mapped_column(String(16), nullable=False, default="email")
    template: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

