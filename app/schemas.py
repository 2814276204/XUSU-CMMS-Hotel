from datetime import datetime
from enum import StrEnum
import re

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.passwords import validate_password_strength


class UserRole(StrEnum):
    ADMIN = "admin"
    ENGINEERING_MANAGER = "engineering_manager"
    TECHNICIAN = "technician"
    REQUESTER = "requester"
    DEPARTMENT_MANAGER = "department_manager"


class WorkOrderStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    PENDING = "pending"
    COMPLETED = "completed"
    CLOSED = "closed"
    CANCELED = "canceled"


class WorkOrderPriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class AreaType(StrEnum):
    ROOM = "room"
    PUBLIC = "public"
    BACK_OF_HOUSE = "back_of_house"
    OUTDOOR = "outdoor"


class WorkOrderSource(StrEnum):
    MANUAL = "manual"
    PHONE = "phone"
    QR_CODE = "qr_code"
    INSPECTION = "inspection"
    PMS = "pms"
    OTHER = "other"


class ImpactLevel(StrEnum):
    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class RoomStatus(StrEnum):
    SALEABLE = "saleable"
    OOS = "oos"
    OOO = "ooo"


class DepartmentKind(StrEnum):
    ENGINEERING = "engineering"
    HOUSEKEEPING = "housekeeping"
    FRONT_OFFICE = "front_office"
    FNB = "fnb"
    SECURITY = "security"
    OTHER = "other"


class AttachmentKind(StrEnum):
    ONSITE = "onsite"
    COMPLETION = "completion"
    INVOICE = "invoice"
    OTHER = "other"


class TransitionAction(StrEnum):
    START = "start"
    PENDING = "pending"
    COMPLETE = "complete"
    ACCEPT = "accept"
    RETURN = "return"
    CLOSE = "close"
    REOPEN = "reopen"
    CANCEL = "cancel"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=1024)


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    display_name: str
    role: UserRole
    is_active: bool
    must_change_password: bool = False
    department_id: str | None = None
    department_name: str | None = None
    phone: str | None = None
    job_title: str | None = None
    is_on_duty: bool = False
    language: str = "zh-CN"


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserSummary
    must_change_password: bool = False


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=12, max_length=1024)

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, value: str) -> str:
        return validate_password_strength(value)


class UserRoleUpdate(BaseModel):
    role: UserRole


class UserCreate(BaseModel):
    email: EmailStr
    display_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=12, max_length=1024)
    role: UserRole = UserRole.REQUESTER
    department_id: str | None = None
    phone: str | None = Field(default=None, max_length=32)
    job_title: str | None = Field(default=None, max_length=100)
    is_on_duty: bool = False

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return validate_password_strength(value)


class UserUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=200)
    role: UserRole | None = None
    is_active: bool | None = None
    department_id: str | None = None
    phone: str | None = Field(default=None, max_length=32)
    job_title: str | None = Field(default=None, max_length=100)
    is_on_duty: bool | None = None

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "UserUpdate":
        for field_name in ("display_name", "role", "is_active", "is_on_duty"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} 不能为 null")
        return self


class PasswordReset(BaseModel):
    password: str = Field(min_length=12, max_length=1024)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return validate_password_strength(value)


class PropertyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    code: str
    timezone: str
    business_day_start_hour: int
    app_title: str | None = None
    login_subtitle: str | None = None
    primary_color: str | None = None
    logo_url: str | None = None
    favicon_url: str | None = None


class PropertyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    business_day_start_hour: int | None = Field(default=None, ge=0, le=23)
    app_title: str | None = Field(default=None, max_length=100)
    login_subtitle: str | None = Field(default=None, max_length=200)
    primary_color: str | None = Field(default=None, max_length=16)

    @field_validator("primary_color")
    @classmethod
    def validate_primary_color(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", cleaned):
            raise ValueError("主题色必须为 #RRGGBB 格式")
        return cleaned.lower()

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "PropertyUpdate":
        for field_name in ("name", "timezone", "business_day_start_hour"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} 不能为 null")
        return self


class BrandingResponse(BaseModel):
    property_name: str
    app_title: str
    login_subtitle: str
    primary_color: str
    logo_url: str | None = None
    favicon_url: str | None = None


class DepartmentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    code: str = Field(min_length=1, max_length=64)
    kind: DepartmentKind = DepartmentKind.OTHER
    is_active: bool = True
    sort_order: int = Field(default=100, ge=0, le=9999)


class DepartmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    code: str | None = Field(default=None, min_length=1, max_length=64)
    kind: DepartmentKind | None = None
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=9999)

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "DepartmentUpdate":
        for field_name in ("name", "code", "kind", "is_active", "sort_order"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} 不能为 null")
        return self


class DepartmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    property_id: str | None
    name: str
    code: str
    kind: DepartmentKind
    is_active: bool
    sort_order: int
    created_at: datetime


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    default_priority: WorkOrderPriority | None = None
    default_team_id: str | None = None
    is_active: bool = True
    sort_order: int = Field(default=100, ge=0, le=9999)


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    default_priority: WorkOrderPriority | None = None
    default_team_id: str | None = None
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=9999)

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "CategoryUpdate":
        for field_name in ("name", "is_active", "sort_order"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} 不能为 null")
        return self


class CategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    property_id: str | None
    name: str
    default_priority: WorkOrderPriority | None
    default_team_id: str | None
    default_team_name: str | None = None
    is_active: bool
    sort_order: int
    created_at: datetime


class SlaPolicyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    priority: WorkOrderPriority | None = None
    category_id: str | None = None
    response_minutes: int = Field(default=30, ge=1, le=525600)
    resolution_minutes: int = Field(default=480, ge=1, le=525600)
    escalate_role: UserRole | None = None
    is_active: bool = True


class SlaPolicyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    priority: WorkOrderPriority | None = None
    category_id: str | None = None
    response_minutes: int | None = Field(default=None, ge=1, le=525600)
    resolution_minutes: int | None = Field(default=None, ge=1, le=525600)
    escalate_role: UserRole | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "SlaPolicyUpdate":
        for field_name in ("name", "response_minutes", "resolution_minutes", "is_active"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} 不能为 null")
        return self


class SlaPolicyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    property_id: str | None
    name: str
    priority: WorkOrderPriority | None
    category_id: str | None
    category_name: str | None = None
    response_minutes: int
    resolution_minutes: int
    escalate_role: UserRole | None
    is_active: bool
    created_at: datetime


class RoomCreate(BaseModel):
    building: str = Field(default="", max_length=32)
    floor: str = Field(default="", max_length=16)
    room_no: str = Field(min_length=1, max_length=32)
    area_type: AreaType = AreaType.ROOM
    room_status: RoomStatus = RoomStatus.SALEABLE
    notes: str = Field(default="", max_length=500)


class RoomUpdate(BaseModel):
    building: str | None = Field(default=None, max_length=32)
    floor: str | None = Field(default=None, max_length=16)
    room_no: str | None = Field(default=None, min_length=1, max_length=32)
    area_type: AreaType | None = None
    room_status: RoomStatus | None = None
    is_active: bool | None = None
    notes: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "RoomUpdate":
        for field_name in ("building", "floor", "room_no", "area_type", "room_status", "is_active", "notes"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} 不能为 null")
        return self


class RoomResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    property_id: str | None
    building: str
    floor: str
    room_no: str
    area_type: AreaType
    qr_token: str
    room_status: RoomStatus
    is_active: bool
    notes: str
    created_at: datetime


class RoomPublicResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    room_no: str
    building: str
    floor: str
    area_type: AreaType
    room_status: RoomStatus


class WorkOrderCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=20000)
    priority: WorkOrderPriority = WorkOrderPriority.MEDIUM
    due_at: datetime | None = None
    building: str | None = Field(default=None, max_length=32)
    floor: str | None = Field(default=None, max_length=16)
    room_no: str | None = Field(default=None, max_length=32)
    area_type: AreaType | None = None
    location_note: str | None = Field(default=None, max_length=200)
    category_id: str | None = None
    source: WorkOrderSource = WorkOrderSource.MANUAL
    reporter_department_id: str | None = None
    impact: ImpactLevel = ImpactLevel.NONE
    room_status: RoomStatus | None = None
    room_qr_token: str | None = Field(default=None, max_length=64)


class WorkOrderUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=20000)
    status: WorkOrderStatus | None = None
    priority: WorkOrderPriority | None = None
    assignee_id: str | None = None
    due_at: datetime | None = None
    building: str | None = Field(default=None, max_length=32)
    floor: str | None = Field(default=None, max_length=16)
    room_no: str | None = Field(default=None, max_length=32)
    area_type: AreaType | None = None
    location_note: str | None = Field(default=None, max_length=200)
    category_id: str | None = None
    source: WorkOrderSource | None = None
    reporter_department_id: str | None = None
    impact: ImpactLevel | None = None
    room_status: RoomStatus | None = None

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "WorkOrderUpdate":
        for field_name in (
            "title",
            "description",
            "status",
            "priority",
            "source",
            "impact",
        ):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} 不能为 null")
        return self


class WorkOrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    number: str
    title: str
    description: str
    status: WorkOrderStatus
    priority: WorkOrderPriority
    creator_id: str
    assignee_id: str | None
    creator_name: str
    assignee_name: str | None
    due_at: datetime | None
    property_id: str | None = None
    property_name: str | None = None
    building: str | None = None
    floor: str | None = None
    room_no: str | None = None
    area_type: AreaType | None = None
    location_note: str | None = None
    category_id: str | None = None
    category_name: str | None = None
    source: WorkOrderSource = WorkOrderSource.MANUAL
    reporter_department_id: str | None = None
    reporter_department_name: str | None = None
    impact: ImpactLevel = ImpactLevel.NONE
    room_status: RoomStatus | None = None
    sla_policy_id: str | None = None
    response_due_at: datetime | None = None
    resolution_due_at: datetime | None = None
    first_responded_at: datetime | None = None
    completed_at: datetime | None = None
    closed_at: datetime | None = None
    cancel_reason: str | None = None
    reopen_count: int = 0
    acceptance_rating: int | None = None
    acceptance_note: str | None = None
    accepted_at: datetime | None = None
    deleted_at: datetime | None = None
    is_response_overdue: bool = False
    is_resolution_overdue: bool = False
    created_at: datetime
    updated_at: datetime


class WorkOrderListResponse(BaseModel):
    items: list[WorkOrderResponse]
    total: int
    page: int
    page_size: int
    pages: int


class TransitionRequest(BaseModel):
    action: TransitionAction
    note: str | None = Field(default=None, max_length=2000)
    assignee_id: str | None = None
    reason: str | None = Field(default=None, max_length=200)
    rating: int | None = Field(default=None, ge=1, le=5)
    acceptance_note: str | None = Field(default=None, max_length=500)


class CommentCreate(BaseModel):
    content: str = Field(min_length=1, max_length=5000)
    is_internal: bool = False


class CommentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    work_order_id: str
    author_id: str | None
    author_name: str
    content: str
    is_internal: bool
    created_at: datetime
    updated_at: datetime


class AttachmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    work_order_id: str
    comment_id: str | None
    kind: AttachmentKind
    filename: str
    content_type: str
    size_bytes: int
    uploaded_by_id: str | None = None
    uploaded_by_name: str
    created_at: datetime


class EventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    work_order_id: str
    actor_id: str | None
    actor_name: str
    event_type: str
    from_value: str | None
    to_value: str | None
    note: str | None
    created_at: datetime


class WorkOrderDetailResponse(WorkOrderResponse):
    comments: list[CommentResponse] = Field(default_factory=list)
    attachments: list[AttachmentResponse] = Field(default_factory=list)
    events: list[EventResponse] = Field(default_factory=list)


class ReportBucket(BaseModel):
    key: str
    label: str
    count: int


class ReportSummary(BaseModel):
    total: int
    open: int
    in_progress: int
    pending: int
    completed: int
    closed: int
    canceled: int
    overdue_response: int
    overdue_resolution: int
    avg_resolution_minutes: float | None
    avg_acceptance_rating: float | None
    acceptance_rate: float | None
    by_category: list[ReportBucket]
    by_department: list[ReportBucket]
    by_building: list[ReportBucket]
    by_priority: list[ReportBucket]


class MetaResponse(BaseModel):
    property: PropertyResponse | None
    departments: list[DepartmentResponse]
    categories: list[CategoryResponse]
    sla_policies: list[SlaPolicyResponse]
    technicians: list[UserSummary]
    rooms: list[RoomResponse]

