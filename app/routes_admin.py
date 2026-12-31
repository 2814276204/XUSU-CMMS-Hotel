from pathlib import Path
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.config import settings
from app.db import get_db
from app.models import (
    Category,
    Department,
    Property,
    Room,
    SlaPolicy,
    User,
    WorkOrder,
)
from app.schemas import (
    BrandingResponse,
    CategoryCreate,
    CategoryResponse,
    CategoryUpdate,
    DepartmentCreate,
    DepartmentResponse,
    DepartmentUpdate,
    MetaResponse,
    PropertyResponse,
    PropertyUpdate,
    RoomCreate,
    RoomPublicResponse,
    RoomResponse,
    RoomUpdate,
    SlaPolicyCreate,
    SlaPolicyResponse,
    SlaPolicyUpdate,
    UserSummary,
)
from app.services import can_manage_config

router = APIRouter(prefix="/api", tags=["基础配置"])

DEFAULT_APP_TITLE = "酒店工单系统"
DEFAULT_LOGIN_SUBTITLE = "客房报修、工程派工、验收与 SLA 管理"
DEFAULT_PRIMARY_COLOR = "#0f766e"
BRANDING_FIELDS = {"logo": "logo_storage_key", "favicon": "favicon_storage_key"}
BRANDING_MEDIA_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
}


def _enum_value(value: object) -> object:
    return value.value if hasattr(value, "value") else value


def _default_property(db: Session) -> Property | None:
    return db.scalar(select(Property).order_by(Property.created_at).limit(1))


def _require_config_admin(user: User) -> None:
    if not can_manage_config(user):
        raise HTTPException(status_code=403, detail="只有管理员或工程主管可以管理基础配置")


def _clean_text(value: str, field: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise HTTPException(status_code=422, detail=f"{field}不能为空")
    return cleaned


def _clean_optional_text(value: str | None, field: str, max_length: int) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > max_length:
        raise HTTPException(status_code=422, detail=f"{field}长度不能超过 {max_length} 个字符")
    return cleaned


def _branding_url(storage_key: str | None, kind: str) -> str | None:
    if not storage_key:
        return None
    return f"/api/branding/{kind}?v={Path(storage_key).stem}"


def _property_response(property_: Property | None) -> PropertyResponse | None:
    if property_ is None:
        return None
    return PropertyResponse.model_validate(property_).model_copy(
        update={
            "logo_url": _branding_url(property_.logo_storage_key, "logo"),
            "favicon_url": _branding_url(property_.favicon_storage_key, "favicon"),
        }
    )


def _branding_response(property_: Property | None) -> BrandingResponse:
    return BrandingResponse(
        property_name=property_.name if property_ else "",
        app_title=(property_.app_title if property_ else None) or DEFAULT_APP_TITLE,
        login_subtitle=(property_.login_subtitle if property_ else None) or DEFAULT_LOGIN_SUBTITLE,
        primary_color=(property_.primary_color if property_ else None) or DEFAULT_PRIMARY_COLOR,
        logo_url=_branding_url(property_.logo_storage_key if property_ else None, "logo"),
        favicon_url=_branding_url(property_.favicon_storage_key if property_ else None, "favicon"),
    )


def _ensure_property(db: Session) -> Property:
    property_ = _default_property(db)
    if property_ is None:
        property_ = Property(name="示例酒店", code=f"HOTEL-{uuid.uuid4().hex[:6].upper()}")
        db.add(property_)
        db.flush()
    return property_


@router.get("/meta", response_model=MetaResponse)
def get_meta(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> MetaResponse:
    property_ = _default_property(db)
    departments = list(
        db.scalars(
            select(Department)
            .where(Department.is_active.is_(True))
            .order_by(Department.sort_order, Department.name)
        )
    )
    categories = list(
        db.scalars(
            select(Category)
            .where(Category.is_active.is_(True))
            .order_by(Category.sort_order, Category.name)
        )
    )
    policies = list(
        db.scalars(
            select(SlaPolicy)
            .where(SlaPolicy.is_active.is_(True))
            .order_by(SlaPolicy.response_minutes)
        )
    )
    technicians = list(
        db.scalars(
            select(User)
            .where(
                User.is_active.is_(True),
                User.role.in_(["admin", "engineering_manager", "technician"]),
            )
            .order_by(User.display_name, User.email)
        )
    )
    rooms = list(
        db.scalars(
            select(Room)
            .where(Room.is_active.is_(True))
            .order_by(Room.building, Room.floor, Room.room_no)
            .limit(500)
        )
    )
    return MetaResponse(
        property=_property_response(property_),
        departments=[DepartmentResponse.model_validate(item) for item in departments],
        categories=[CategoryResponse.model_validate(item) for item in categories],
        sla_policies=[SlaPolicyResponse.model_validate(item) for item in policies],
        technicians=[UserSummary.model_validate(item) for item in technicians],
        rooms=[RoomResponse.model_validate(item) for item in rooms],
    )


@router.get("/rooms", response_model=list[RoomResponse])
def list_rooms(
    q: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[Room]:
    query = select(Room).where(Room.is_active.is_(True))
    if q:
        keyword = f"%{q.strip()}%"
        query = query.where(
            Room.room_no.ilike(keyword)
            | Room.building.ilike(keyword)
            | Room.floor.ilike(keyword)
        )
    return list(
        db.scalars(query.order_by(Room.building, Room.floor, Room.room_no).limit(limit))
    )


@router.get("/rooms/qr/{qr_token}", response_model=RoomPublicResponse)
def lookup_room_by_qr(
    qr_token: str,
    db: Session = Depends(get_db),
) -> Room:
    room = db.scalar(
        select(Room).where(Room.qr_token == qr_token, Room.is_active.is_(True))
    )
    if room is None:
        raise HTTPException(status_code=404, detail="未找到对应的房间二维码")
    return room


@router.get("/branding", response_model=BrandingResponse)
def get_branding(db: Session = Depends(get_db)) -> BrandingResponse:
    return _branding_response(_default_property(db))


def _branding_path(storage_key: str | None) -> Path | None:
    if not storage_key:
        return None
    parts = Path(storage_key).parts
    if len(parts) != 2 or parts[0] != "branding" or parts[1] in {"", ".", ".."}:
        return None
    return Path(settings.upload_dir) / parts[0] / parts[1]


def _branding_file(db: Session, kind: str) -> FileResponse:
    property_ = _default_property(db)
    storage_key = getattr(property_, BRANDING_FIELDS[kind]) if property_ else None
    path = _branding_path(storage_key)
    if path is None or not path.is_file():
        raise HTTPException(status_code=404, detail="未配置品牌图片")
    media_type = BRANDING_MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream")
    return FileResponse(
        path,
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=300"},
    )


@router.get("/branding/logo")
def get_branding_logo(db: Session = Depends(get_db)) -> FileResponse:
    return _branding_file(db, "logo")


@router.get("/branding/favicon")
def get_branding_favicon(db: Session = Depends(get_db)) -> FileResponse:
    return _branding_file(db, "favicon")


@router.get("/admin/property", response_model=PropertyResponse | None)
def get_property(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PropertyResponse | None:
    _require_config_admin(user)
    return _property_response(_default_property(db))


@router.patch("/admin/property", response_model=PropertyResponse)
def update_property(
    payload: PropertyUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PropertyResponse:
    _require_config_admin(user)
    property_ = _ensure_property(db)
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        if field == "name":
            value = _clean_text(value, "物业名称")
        elif field == "timezone":
            value = _clean_text(value, "时区")
        elif field == "app_title":
            value = _clean_optional_text(value, "系统标题", 100)
        elif field == "login_subtitle":
            value = _clean_optional_text(value, "登录副标题", 200)
        elif field == "primary_color":
            value = _clean_optional_text(value, "主题色", 16)
            if value is not None:
                value = value.lower()
        setattr(property_, field, value)
    db.commit()
    db.refresh(property_)
    return _property_response(property_)


def _detect_branding_image(content: bytes) -> tuple[str, str] | None:
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", ".png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", ".jpg"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp", ".webp"
    if content.startswith(b"\x00\x00\x01\x00"):
        return "image/x-icon", ".ico"
    return None


def _delete_branding_file(storage_key: str | None) -> None:
    path = _branding_path(storage_key)
    if path is None:
        return
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def _upload_branding_asset(
    db: Session,
    user: User,
    kind: str,
    file: UploadFile,
) -> PropertyResponse:
    _require_config_admin(user)
    filename = (file.filename or "").strip()
    lowered = filename.lower()
    if lowered.endswith((".svg", ".svgz")):
        raise HTTPException(status_code=422, detail="不支持 SVG 图片，请使用 PNG、JPG、WebP 或 ICO")
    if not lowered.endswith((".png", ".jpg", ".jpeg", ".webp", ".ico")):
        raise HTTPException(status_code=422, detail="仅支持 PNG、JPG、WebP 或 ICO 图片")
    content = file.file.read(settings.max_branding_bytes + 1)
    if not content:
        raise HTTPException(status_code=422, detail="图片内容为空")
    if len(content) > settings.max_branding_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"图片大小不能超过 {settings.max_branding_bytes // (1024 * 1024)} MB",
        )
    detected = _detect_branding_image(content)
    if detected is None:
        raise HTTPException(status_code=422, detail="仅支持 PNG、JPG、WebP 或 ICO 图片")
    _, suffix = detected
    property_ = _ensure_property(db)
    field_name = BRANDING_FIELDS[kind]
    old_key = getattr(property_, field_name)
    storage_key = f"branding/{uuid.uuid4().hex}{suffix}"
    path = _branding_path(storage_key)
    if path is None:
        raise HTTPException(status_code=500, detail="无法保存品牌图片")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    setattr(property_, field_name, storage_key)
    try:
        db.commit()
    except Exception:
        db.rollback()
        path.unlink(missing_ok=True)
        raise
    if old_key and old_key != storage_key:
        _delete_branding_file(old_key)
    db.refresh(property_)
    return _property_response(property_)


@router.post("/admin/property/logo", response_model=PropertyResponse)
def upload_property_logo(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PropertyResponse:
    return _upload_branding_asset(db, user, "logo", file)


@router.post("/admin/property/favicon", response_model=PropertyResponse)
def upload_property_favicon(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PropertyResponse:
    return _upload_branding_asset(db, user, "favicon", file)


@router.delete("/admin/property/logo", status_code=status.HTTP_204_NO_CONTENT)
def delete_property_logo(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    return _delete_branding_asset(db, user, "logo")


@router.delete("/admin/property/favicon", status_code=status.HTTP_204_NO_CONTENT)
def delete_property_favicon(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    return _delete_branding_asset(db, user, "favicon")


def _delete_branding_asset(db: Session, user: User, kind: str) -> Response:
    _require_config_admin(user)
    property_ = _default_property(db)
    if property_ is not None:
        field_name = BRANDING_FIELDS[kind]
        old_key = getattr(property_, field_name)
        if old_key:
            setattr(property_, field_name, None)
            db.commit()
            _delete_branding_file(old_key)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/admin/departments", response_model=list[DepartmentResponse])
def list_departments(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[Department]:
    _require_config_admin(user)
    return list(
        db.scalars(select(Department).order_by(Department.sort_order, Department.name))
    )


@router.post(
    "/admin/departments",
    response_model=DepartmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_department(
    payload: DepartmentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Department:
    _require_config_admin(user)
    property_ = _default_property(db)
    code = _clean_text(payload.code, "部门编码")
    name = _clean_text(payload.name, "部门名称")
    existing = db.scalar(select(Department).where(Department.code == code))
    if existing is not None:
        raise HTTPException(status_code=409, detail="部门编码已存在")
    department = Department(
        property_id=property_.id if property_ else None,
        name=name,
        code=code,
        kind=_enum_value(payload.kind),
        is_active=payload.is_active,
        sort_order=payload.sort_order,
    )
    db.add(department)
    db.commit()
    db.refresh(department)
    return department


@router.patch("/admin/departments/{department_id}", response_model=DepartmentResponse)
def update_department(
    department_id: str,
    payload: DepartmentUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Department:
    _require_config_admin(user)
    department = db.get(Department, department_id)
    if department is None:
        raise HTTPException(status_code=404, detail="部门不存在")
    changes = payload.model_dump(exclude_unset=True)
    if "code" in changes:
        changes["code"] = _clean_text(changes["code"], "部门编码")
        duplicate = db.scalar(
            select(Department).where(
                Department.code == changes["code"], Department.id != department.id
            )
        )
        if duplicate is not None:
            raise HTTPException(status_code=409, detail="部门编码已存在")
    if "name" in changes:
        changes["name"] = _clean_text(changes["name"], "部门名称")
    if "kind" in changes:
        changes["kind"] = _enum_value(changes["kind"])
    for field, value in changes.items():
        setattr(department, field, value)
    db.commit()
    db.refresh(department)
    return department


@router.delete("/admin/departments/{department_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_department(
    department_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    _require_config_admin(user)
    department = db.get(Department, department_id)
    if department is None:
        raise HTTPException(status_code=404, detail="部门不存在")
    department.is_active = False
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/admin/categories", response_model=list[CategoryResponse])
def list_categories(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[Category]:
    _require_config_admin(user)
    return list(db.scalars(select(Category).order_by(Category.sort_order, Category.name)))


@router.post(
    "/admin/categories",
    response_model=CategoryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_category(
    payload: CategoryCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Category:
    _require_config_admin(user)
    property_ = _default_property(db)
    name = _clean_text(payload.name, "类别名称")
    if payload.default_team_id:
        team = db.get(Department, payload.default_team_id)
        if team is None or not team.is_active:
            raise HTTPException(status_code=422, detail="默认处理部门不存在或已停用")
    category = Category(
        property_id=property_.id if property_ else None,
        name=name,
        default_priority=_enum_value(payload.default_priority) if payload.default_priority else None,
        default_team_id=payload.default_team_id,
        is_active=payload.is_active,
        sort_order=payload.sort_order,
    )
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


@router.patch("/admin/categories/{category_id}", response_model=CategoryResponse)
def update_category(
    category_id: str,
    payload: CategoryUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Category:
    _require_config_admin(user)
    category = db.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="类别不存在")
    changes = payload.model_dump(exclude_unset=True)
    if "name" in changes:
        changes["name"] = _clean_text(changes["name"], "类别名称")
    if "default_priority" in changes and changes["default_priority"] is not None:
        changes["default_priority"] = _enum_value(changes["default_priority"])
    if "default_team_id" in changes and changes["default_team_id"]:
        team = db.get(Department, changes["default_team_id"])
        if team is None or not team.is_active:
            raise HTTPException(status_code=422, detail="默认处理部门不存在或已停用")
    for field, value in changes.items():
        setattr(category, field, value)
    db.commit()
    db.refresh(category)
    return category


@router.delete("/admin/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_category(
    category_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    _require_config_admin(user)
    category = db.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="类别不存在")
    category.is_active = False
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/admin/sla-policies", response_model=list[SlaPolicyResponse])
def list_sla_policies(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[SlaPolicy]:
    _require_config_admin(user)
    return list(db.scalars(select(SlaPolicy).order_by(SlaPolicy.response_minutes)))


@router.post(
    "/admin/sla-policies",
    response_model=SlaPolicyResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_sla_policy(
    payload: SlaPolicyCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> SlaPolicy:
    _require_config_admin(user)
    property_ = _default_property(db)
    name = _clean_text(payload.name, "策略名称")
    if payload.category_id:
        category = db.get(Category, payload.category_id)
        if category is None:
            raise HTTPException(status_code=422, detail="关联类别不存在")
    policy = SlaPolicy(
        property_id=property_.id if property_ else None,
        name=name,
        priority=_enum_value(payload.priority) if payload.priority else None,
        category_id=payload.category_id,
        response_minutes=payload.response_minutes,
        resolution_minutes=payload.resolution_minutes,
        escalate_role=_enum_value(payload.escalate_role) if payload.escalate_role else None,
        is_active=payload.is_active,
    )
    db.add(policy)
    db.commit()
    db.refresh(policy)
    return policy


@router.patch("/admin/sla-policies/{policy_id}", response_model=SlaPolicyResponse)
def update_sla_policy(
    policy_id: str,
    payload: SlaPolicyUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> SlaPolicy:
    _require_config_admin(user)
    policy = db.get(SlaPolicy, policy_id)
    if policy is None:
        raise HTTPException(status_code=404, detail="SLA 策略不存在")
    changes = payload.model_dump(exclude_unset=True)
    if "name" in changes:
        changes["name"] = _clean_text(changes["name"], "策略名称")
    if "priority" in changes and changes["priority"] is not None:
        changes["priority"] = _enum_value(changes["priority"])
    if "escalate_role" in changes and changes["escalate_role"] is not None:
        changes["escalate_role"] = _enum_value(changes["escalate_role"])
    if "category_id" in changes and changes["category_id"]:
        if db.get(Category, changes["category_id"]) is None:
            raise HTTPException(status_code=422, detail="关联类别不存在")
    for field, value in changes.items():
        setattr(policy, field, value)
    db.commit()
    db.refresh(policy)
    return policy


@router.delete("/admin/sla-policies/{policy_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_sla_policy(
    policy_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    _require_config_admin(user)
    policy = db.get(SlaPolicy, policy_id)
    if policy is None:
        raise HTTPException(status_code=404, detail="SLA 策略不存在")
    policy.is_active = False
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/admin/rooms", response_model=list[RoomResponse])
def list_admin_rooms(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[Room]:
    _require_config_admin(user)
    return list(
        db.scalars(select(Room).order_by(Room.building, Room.floor, Room.room_no))
    )


@router.post("/admin/rooms", response_model=RoomResponse, status_code=status.HTTP_201_CREATED)
def create_room(
    payload: RoomCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Room:
    _require_config_admin(user)
    property_ = _default_property(db)
    room_no = _clean_text(payload.room_no, "房号")
    duplicate = db.scalar(
        select(Room).where(
            Room.room_no == room_no,
            Room.building == payload.building.strip(),
            Room.property_id == (property_.id if property_ else None),
        )
    )
    if duplicate is not None:
        raise HTTPException(status_code=409, detail="该楼栋房号已存在")
    room = Room(
        property_id=property_.id if property_ else None,
        building=payload.building.strip(),
        floor=payload.floor.strip(),
        room_no=room_no,
        area_type=_enum_value(payload.area_type),
        room_status=_enum_value(payload.room_status),
        qr_token=str(uuid.uuid4()),
        notes=payload.notes.strip(),
    )
    db.add(room)
    db.commit()
    db.refresh(room)
    return room


@router.patch("/admin/rooms/{room_id}", response_model=RoomResponse)
def update_room(
    room_id: str,
    payload: RoomUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Room:
    _require_config_admin(user)
    room = db.get(Room, room_id)
    if room is None:
        raise HTTPException(status_code=404, detail="房间不存在")
    changes = payload.model_dump(exclude_unset=True)
    for field in ("building", "floor", "notes"):
        if field in changes:
            changes[field] = changes[field].strip()
    if "room_no" in changes:
        changes["room_no"] = _clean_text(changes["room_no"], "房号")
    if "area_type" in changes:
        changes["area_type"] = _enum_value(changes["area_type"])
    if "room_status" in changes:
        changes["room_status"] = _enum_value(changes["room_status"])
    for field, value in changes.items():
        setattr(room, field, value)
    db.commit()
    db.refresh(room)
    return room


@router.delete("/admin/rooms/{room_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_room(
    room_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    _require_config_admin(user)
    room = db.get(Room, room_id)
    if room is None:
        raise HTTPException(status_code=404, detail="房间不存在")
    room.is_active = False
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
