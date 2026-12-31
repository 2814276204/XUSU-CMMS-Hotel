from datetime import datetime, timezone
import math
from pathlib import Path
import uuid

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.config import settings
from app.db import get_db
from app.models import (
    Attachment,
    Category,
    Department,
    Property,
    Room,
    SlaPolicy,
    User,
    WorkOrder,
    WorkOrderComment,
    WorkOrderEvent,
    utc_now,
)
from app.schemas import (
    AttachmentKind,
    AttachmentResponse,
    CommentCreate,
    CommentResponse,
    EventResponse,
    TransitionAction,
    TransitionRequest,
    UserRole,
    WorkOrderCreate,
    WorkOrderDetailResponse,
    WorkOrderListResponse,
    WorkOrderPriority,
    WorkOrderResponse,
    WorkOrderSource,
    WorkOrderStatus,
    WorkOrderUpdate,
)
from app.services import (
    apply_sla,
    can_assign,
    can_manage_config,
    can_manage_work_orders,
    can_view_internal_comments,
    can_view_work_order,
    deliver_pending_notifications,
    delete_upload,
    notify_order,
    record_comment,
    record_event,
    save_upload,
    validate_assignee,
    validate_category,
    validate_department,
)

router = APIRouter(prefix="/api/work-orders", tags=["工单"])

LEGACY_STATUS_TRANSITIONS: dict[str, set[str]] = {
    "open": {"in_progress", "pending", "completed", "closed", "canceled"},
    "in_progress": {"pending", "completed", "closed", "canceled"},
    "pending": {"in_progress", "completed", "closed", "canceled"},
    "completed": {"closed"},
    "closed": set(),
    "canceled": set(),
}

LEGACY_STATUS_ACTIONS: dict[str, TransitionAction] = {
    "in_progress": TransitionAction.START,
    "pending": TransitionAction.PENDING,
    "completed": TransitionAction.COMPLETE,
    "closed": TransitionAction.CLOSE,
    "canceled": TransitionAction.CANCEL,
}

ACTION_SOURCE_STATES: dict[TransitionAction, set[str]] = {
    TransitionAction.START: {"open", "pending"},
    TransitionAction.PENDING: {"open", "in_progress"},
    TransitionAction.COMPLETE: {"open", "in_progress", "pending"},
    TransitionAction.ACCEPT: {"completed"},
    TransitionAction.RETURN: {"completed"},
    TransitionAction.CLOSE: {"open", "in_progress", "pending", "completed"},
    TransitionAction.REOPEN: {"closed", "canceled"},
    TransitionAction.CANCEL: {"open", "pending", "in_progress"},
}

NON_STAFF_EDITABLE_FIELDS = {"title", "description", "priority", "due_at"}
ENUM_FIELDS = {"priority", "source", "impact", "area_type", "room_status", "status"}
TEXT_FIELDS = {"title", "description", "building", "floor", "room_no", "location_note"}
FIELD_LABELS = {
    "title": "标题",
    "description": "描述",
    "priority": "优先级",
    "due_at": "截止时间",
    "assignee_id": "负责人",
    "building": "楼栋",
    "floor": "楼层",
    "room_no": "房号",
    "area_type": "区域类型",
    "location_note": "位置说明",
    "category_id": "维修类别",
    "source": "来源",
    "reporter_department_id": "报修部门",
    "impact": "影响程度",
    "room_status": "房态",
}


def _enum_value(value: object) -> object:
    return value.value if hasattr(value, "value") else value


def _require_staff(user: User) -> None:
    if not can_manage_work_orders(user):
        raise HTTPException(status_code=403, detail="没有执行此操作的权限")


def _default_property(db: Session) -> Property | None:
    return db.scalar(select(Property).order_by(Property.created_at).limit(1))


def _event_recipients(order: WorkOrder) -> list[str | None]:
    return [order.creator_id, order.assignee_id]


def _load_order(db: Session, work_order_id: str, *, include_deleted: bool = False) -> WorkOrder | None:
    query = select(WorkOrder).where(WorkOrder.id == work_order_id)
    if not include_deleted:
        query = query.where(WorkOrder.deleted_at.is_(None))
    return db.scalar(query)


def _get_visible_order(db: Session, work_order_id: str, user: User) -> WorkOrder:
    order = _load_order(db, work_order_id)
    if order is None or not can_view_work_order(user, order):
        raise HTTPException(status_code=404, detail="工单不存在")
    return order


def _visibility_filter(user: User):
    if user.role in {"admin", "engineering_manager", "technician"}:
        return None
    if user.role == "department_manager" and user.department_id:
        return or_(
            WorkOrder.creator_id == user.id,
            WorkOrder.reporter_department_id == user.department_id,
        )
    return WorkOrder.creator_id == user.id


def _apply_filters(
    query,
    *,
    q: str | None = None,
    status_filter: WorkOrderStatus | None = None,
    priority: WorkOrderPriority | None = None,
    category_id: str | None = None,
    assignee_id: str | None = None,
    unassigned: bool = False,
    creator_id: str | None = None,
    building: str | None = None,
    floor: str | None = None,
    room_no: str | None = None,
    source: WorkOrderSource | None = None,
    room_status: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    overdue: bool = False,
):
    if q and q.strip():
        keyword = f"%{q.strip()}%"
        query = query.where(
            WorkOrder.number.ilike(keyword)
            | WorkOrder.title.ilike(keyword)
            | WorkOrder.description.ilike(keyword)
            | WorkOrder.room_no.ilike(keyword)
            | WorkOrder.location_note.ilike(keyword)
        )
    if status_filter is not None:
        query = query.where(WorkOrder.status == _enum_value(status_filter))
    if priority is not None:
        query = query.where(WorkOrder.priority == _enum_value(priority))
    if category_id:
        query = query.where(WorkOrder.category_id == category_id)
    if unassigned:
        query = query.where(WorkOrder.assignee_id.is_(None))
    elif assignee_id:
        query = query.where(WorkOrder.assignee_id == assignee_id)
    if creator_id:
        query = query.where(WorkOrder.creator_id == creator_id)
    if building:
        query = query.where(WorkOrder.building == building)
    if floor:
        query = query.where(WorkOrder.floor == floor)
    if room_no:
        query = query.where(WorkOrder.room_no == room_no)
    if source is not None:
        query = query.where(WorkOrder.source == _enum_value(source))
    if room_status:
        query = query.where(WorkOrder.room_status == room_status)
    if date_from is not None:
        query = query.where(WorkOrder.created_at >= date_from)
    if date_to is not None:
        query = query.where(WorkOrder.created_at <= date_to)
    if overdue:
        now = utc_now()
        query = query.where(
            WorkOrder.status.notin_(["completed", "closed", "canceled"]),
            or_(
                (WorkOrder.response_due_at.is_not(None))
                & (WorkOrder.response_due_at < now)
                & (WorkOrder.first_responded_at.is_(None)),
                (WorkOrder.resolution_due_at.is_not(None))
                & (WorkOrder.resolution_due_at < now),
            ),
        )
    return query


def _sort_query(query, sort: str):
    priority_order = case(
        (WorkOrder.priority == "urgent", 0),
        (WorkOrder.priority == "high", 1),
        (WorkOrder.priority == "medium", 2),
        else_=3,
    )
    if sort == "created_asc":
        return query.order_by(WorkOrder.created_at.asc())
    if sort == "updated_desc":
        return query.order_by(WorkOrder.updated_at.desc())
    if sort == "priority_desc":
        return query.order_by(priority_order.asc(), WorkOrder.created_at.desc())
    if sort == "resolution_due_asc":
        return query.order_by(
            WorkOrder.resolution_due_at.is_(None),
            WorkOrder.resolution_due_at.asc(),
            WorkOrder.created_at.desc(),
        )
    return query.order_by(WorkOrder.created_at.desc())


def _paginate(db: Session, query, page: int, page_size: int) -> tuple[list[WorkOrder], int]:
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
    items = list(
        db.scalars(query.offset((page - 1) * page_size).limit(page_size))
    )
    return items, total


@router.get("", response_model=WorkOrderListResponse)
def list_work_orders(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    q: str | None = Query(default=None, max_length=100),
    status_filter: WorkOrderStatus | None = Query(default=None, alias="status"),
    priority: WorkOrderPriority | None = None,
    category_id: str | None = None,
    assignee_id: str | None = None,
    unassigned: bool = False,
    mine: bool = False,
    assigned_to_me: bool = False,
    building: str | None = None,
    floor: str | None = None,
    room_no: str | None = None,
    source: WorkOrderSource | None = None,
    room_status: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    overdue: bool = False,
    sort: str = Query(default="created_desc", max_length=32),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> WorkOrderListResponse:
    query = select(WorkOrder).where(WorkOrder.deleted_at.is_(None))
    visibility = _visibility_filter(user)
    if visibility is not None:
        query = query.where(visibility)
    if mine:
        query = query.where(WorkOrder.creator_id == user.id)
    if assigned_to_me:
        query = query.where(WorkOrder.assignee_id == user.id)
    query = _apply_filters(
        query,
        q=q,
        status_filter=status_filter,
        priority=priority,
        category_id=category_id,
        assignee_id=assignee_id,
        unassigned=unassigned,
        building=building,
        floor=floor,
        room_no=room_no,
        source=source,
        room_status=room_status,
        date_from=date_from,
        date_to=date_to,
        overdue=overdue,
    )
    query = _sort_query(query, sort)
    items, total = _paginate(db, query, page, page_size)
    return WorkOrderListResponse(
        items=[WorkOrderResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        pages=max(1, math.ceil(total / page_size)) if page_size else 1,
    )


@router.get("/deleted", response_model=WorkOrderListResponse)
def list_deleted_work_orders(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> WorkOrderListResponse:
    if not can_manage_config(user):
        raise HTTPException(status_code=403, detail="只有管理员或工程主管可以查看回收站")
    query = (
        select(WorkOrder)
        .where(WorkOrder.deleted_at.is_not(None))
        .order_by(WorkOrder.deleted_at.desc())
    )
    items, total = _paginate(db, query, page, page_size)
    return WorkOrderListResponse(
        items=[WorkOrderResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        pages=max(1, math.ceil(total / page_size)),
    )


@router.post("", response_model=WorkOrderResponse, status_code=status.HTTP_201_CREATED)
def create_work_order(
    payload: WorkOrderCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> WorkOrder:
    title = payload.title.strip()
    if not title:
        raise HTTPException(status_code=422, detail="标题不能为空")

    property_ = _default_property(db)
    property_id = property_.id if property_ else None
    category = validate_category(db, payload.category_id, property_id)
    department = validate_department(db, payload.reporter_department_id)

    room = None
    if payload.room_qr_token:
        room = db.scalar(
            select(Room).where(
                Room.qr_token == payload.room_qr_token, Room.is_active.is_(True)
            )
        )
        if room is None:
            raise HTTPException(status_code=404, detail="未找到对应的房间二维码")

    priority = _enum_value(payload.priority)
    if "priority" not in payload.model_fields_set and category and category.default_priority:
        priority = category.default_priority

    now = utc_now()
    work_order = WorkOrder(
        number=f"WO-{now:%Y%m%d}-{uuid.uuid4().hex[:8].upper()}",
        title=title,
        description=payload.description.strip(),
        status=WorkOrderStatus.OPEN,
        priority=priority,
        creator_id=user.id,
        due_at=payload.due_at,
        property_id=property_id,
        building=room.building if room is not None else (payload.building.strip() if payload.building else None),
        floor=room.floor if room is not None else (payload.floor.strip() if payload.floor else None),
        room_no=room.room_no if room is not None else (payload.room_no.strip() if payload.room_no else None),
        area_type=(
            room.area_type
            if room is not None
            else (_enum_value(payload.area_type) if payload.area_type else None)
        ),
        location_note=payload.location_note.strip() if payload.location_note else None,
        category_id=category.id if category else None,
        source=(
            WorkOrderSource.QR_CODE.value
            if room is not None and payload.source == WorkOrderSource.MANUAL
            else _enum_value(payload.source)
        ),
        reporter_department_id=department.id if department else user.department_id,
        impact=_enum_value(payload.impact),
        room_status=(
            _enum_value(payload.room_status)
            if payload.room_status
            else (
                room.room_status
                if room is not None and room.room_status != "saleable"
                else None
            )
        ),
        created_at=now,
        updated_at=now,
    )
    apply_sla(db, work_order, created_at=now)
    db.add(work_order)
    db.flush()
    record_event(
        db,
        work_order,
        user,
        "created",
        to_value=work_order.status,
        note=work_order.title,
    )

    recipient_ids: list[str | None] = [user.id]
    if work_order.assignee_id:
        recipient_ids.append(work_order.assignee_id)
    else:
        staff = db.scalars(
            select(User).where(
                User.is_active.is_(True),
                User.role.in_(["admin", "engineering_manager"]),
            )
        )
        recipient_ids.extend(person.id for person in staff)
        on_duty = db.scalars(
            select(User).where(
                User.is_active.is_(True),
                User.role == UserRole.TECHNICIAN,
                User.is_on_duty.is_(True),
            )
        )
        recipient_ids.extend(person.id for person in on_duty)
    notify_order(db, work_order, template="created", user_ids=recipient_ids)
    db.commit()
    db.refresh(work_order)
    background_tasks.add_task(deliver_pending_notifications)
    return work_order


@router.get("/{work_order_id}", response_model=WorkOrderDetailResponse)
def get_work_order(
    work_order_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> WorkOrderDetailResponse:
    work_order = _get_visible_order(db, work_order_id, user)
    comments_query = (
        select(WorkOrderComment)
        .where(WorkOrderComment.work_order_id == work_order.id)
        .order_by(WorkOrderComment.created_at.asc())
    )
    if not can_view_internal_comments(user):
        comments_query = comments_query.where(WorkOrderComment.is_internal.is_(False))
    comments = list(db.scalars(comments_query))
    attachments = list(
        db.scalars(
            select(Attachment)
            .where(Attachment.work_order_id == work_order.id)
            .order_by(Attachment.created_at.asc())
        )
    )
    events = list(
        db.scalars(
            select(WorkOrderEvent)
            .where(WorkOrderEvent.work_order_id == work_order.id)
            .order_by(WorkOrderEvent.created_at.asc())
        )
    )
    base = WorkOrderResponse.model_validate(work_order)
    return WorkOrderDetailResponse(
        **base.model_dump(),
        comments=[CommentResponse.model_validate(item) for item in comments],
        attachments=[AttachmentResponse.model_validate(item) for item in attachments],
        events=[EventResponse.model_validate(item) for item in events],
    )


def _apply_action(
    db: Session,
    order: WorkOrder,
    actor: User,
    action: TransitionAction,
    *,
    note: str | None = None,
    assignee_id: str | None = None,
    reason: str | None = None,
    rating: int | None = None,
    acceptance_note: str | None = None,
) -> None:
    is_staff = can_manage_work_orders(actor)
    is_creator = actor.id == order.creator_id
    can_view = can_view_work_order(actor, order)
    if action in {
        TransitionAction.START,
        TransitionAction.PENDING,
        TransitionAction.COMPLETE,
    }:
        if not is_staff:
            raise HTTPException(status_code=403, detail="只有维修人员可以执行此操作")
    elif action == TransitionAction.CANCEL:
        if order.status == "in_progress" and not is_staff:
            raise HTTPException(status_code=403, detail="工单处理中只有维修人员可以取消")
        if not is_staff and not is_creator and not (
            actor.role == "department_manager" and can_view
        ):
            raise HTTPException(status_code=403, detail="没有取消此工单的权限")
    elif action == TransitionAction.CLOSE:
        if not is_staff and order.status != "completed":
            raise HTTPException(status_code=403, detail="报修人只能验收已完成工单")
        if not is_staff and not is_creator and not (
            actor.role == "department_manager" and can_view
        ):
            raise HTTPException(status_code=403, detail="没有关闭此工单的权限")
    elif action == TransitionAction.REOPEN:
        if not is_staff and order.status == "canceled":
            raise HTTPException(status_code=403, detail="已取消工单只能由维修人员重新打开")
        if not is_staff and not is_creator and not (
            actor.role == "department_manager" and can_view
        ):
            raise HTTPException(status_code=403, detail="没有重新打开此工单的权限")
    else:
        if not is_staff and not is_creator and not (
            actor.role == "department_manager" and can_view
        ):
            raise HTTPException(status_code=403, detail="没有执行此操作的权限")

    if order.status not in ACTION_SOURCE_STATES[action]:
        raise HTTPException(
            status_code=422,
            detail=f"不允许从 {order.status} 状态执行 {action.value} 操作",
        )

    now = utc_now()
    old_status = order.status
    note_text = note.strip() if note and note.strip() else None
    if action == TransitionAction.RETURN and not note_text:
        raise HTTPException(status_code=422, detail="退回工单必须填写原因")

    if action in {TransitionAction.START, TransitionAction.REOPEN}:
        if assignee_id is not None:
            assignee = validate_assignee(db, assignee_id)
            if assignee and order.assignee_id != assignee.id:
                old_name = order.assignee.display_name if order.assignee else None
                order.assignee_id = assignee.id
                record_event(
                    db,
                    order,
                    actor,
                    "assigned",
                    from_value=old_name,
                    to_value=assignee.display_name,
                )
        elif action == TransitionAction.START and order.assignee_id is None and is_staff:
            order.assignee_id = actor.id
            record_event(
                db,
                order,
                actor,
                "assigned",
                from_value=None,
                to_value=actor.display_name,
            )
    elif action == TransitionAction.CANCEL and assignee_id is not None:
        raise HTTPException(status_code=422, detail="取消工单不能同时指派负责人")

    if action == TransitionAction.START:
        order.status = "in_progress"
        order.first_responded_at = order.first_responded_at or now
        record_event(
            db,
            order,
            actor,
            "status_changed",
            from_value=old_status,
            to_value=order.status,
            note=note_text,
        )
    elif action == TransitionAction.PENDING:
        order.status = "pending"
        order.first_responded_at = order.first_responded_at or now
        record_event(
            db,
            order,
            actor,
            "status_changed",
            from_value=old_status,
            to_value=order.status,
            note=note_text,
        )
    elif action == TransitionAction.COMPLETE:
        order.status = "completed"
        order.first_responded_at = order.first_responded_at or now
        order.completed_at = now
        record_event(
            db,
            order,
            actor,
            "status_changed",
            from_value=old_status,
            to_value=order.status,
            note=note_text,
        )
    elif action == TransitionAction.ACCEPT:
        order.status = "closed"
        order.accepted_at = now
        order.closed_at = now
        if rating is not None:
            order.acceptance_rating = rating
        if acceptance_note and acceptance_note.strip():
            order.acceptance_note = acceptance_note.strip()
        record_event(
            db,
            order,
            actor,
            "status_changed",
            from_value=old_status,
            to_value=order.status,
            note=note_text
            or (
                f"验收通过，评分 {rating} 星" if rating is not None else "验收通过"
            ),
        )
    elif action == TransitionAction.RETURN:
        order.status = "in_progress"
        order.reopen_count += 1
        order.completed_at = None
        order.accepted_at = None
        order.acceptance_rating = None
        order.acceptance_note = None
        record_event(
            db,
            order,
            actor,
            "returned",
            from_value=old_status,
            to_value=order.status,
            note=note_text,
        )
    elif action == TransitionAction.CLOSE:
        order.status = "closed"
        order.closed_at = now
        order.accepted_at = order.accepted_at or now
        order.completed_at = order.completed_at or now
        order.first_responded_at = order.first_responded_at or now
        record_event(
            db,
            order,
            actor,
            "status_changed",
            from_value=old_status,
            to_value=order.status,
            note=note_text,
        )
    elif action == TransitionAction.REOPEN:
        order.status = "in_progress" if order.assignee_id else "open"
        order.reopen_count += 1
        order.closed_at = None
        order.completed_at = None
        order.accepted_at = None
        order.acceptance_rating = None
        order.acceptance_note = None
        order.cancel_reason = None
        record_event(
            db,
            order,
            actor,
            "reopened",
            from_value=old_status,
            to_value=order.status,
            note=note_text,
        )
    elif action == TransitionAction.CANCEL:
        order.status = "canceled"
        order.cancel_reason = (reason or note_text or "").strip() or None
        record_event(
            db,
            order,
            actor,
            "status_changed",
            from_value=old_status,
            to_value=order.status,
            note=order.cancel_reason,
        )

    order.updated_at = now
    notify_order(
        db,
        order,
        template="status_changed",
        user_ids=_event_recipients(order),
    )


@router.post("/{work_order_id}/transitions", response_model=WorkOrderResponse)
def transition_work_order(
    work_order_id: str,
    payload: TransitionRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> WorkOrder:
    work_order = _get_visible_order(db, work_order_id, user)
    _apply_action(
        db,
        work_order,
        user,
        payload.action,
        note=payload.note,
        assignee_id=payload.assignee_id,
        reason=payload.reason,
        rating=payload.rating,
        acceptance_note=payload.acceptance_note,
    )
    db.commit()
    db.refresh(work_order)
    background_tasks.add_task(deliver_pending_notifications)
    return work_order


@router.patch("/{work_order_id}", response_model=WorkOrderResponse)
def update_work_order(
    work_order_id: str,
    payload: WorkOrderUpdate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> WorkOrder:
    work_order = _get_visible_order(db, work_order_id, user)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="没有提供可更新的字段")

    is_staff = can_manage_work_orders(user)
    if not is_staff:
        if work_order.status != "open":
            raise HTTPException(status_code=403, detail="工单开始处理后不能由报修人修改")
        if set(changes) - NON_STAFF_EDITABLE_FIELDS:
            raise HTTPException(status_code=403, detail="报修人只能修改本人未处理工单的基本信息")

    requested_status = changes.pop("status", None)
    if "assignee_id" in changes:
        if not can_assign(user):
            raise HTTPException(status_code=403, detail="没有指派负责人的权限")
        assignee_id = changes["assignee_id"]
        assignee = validate_assignee(db, assignee_id)
        old_assignee_id = work_order.assignee_id
        if old_assignee_id != assignee_id:
            old_name = work_order.assignee.display_name if work_order.assignee else None
            work_order.assignee_id = assignee_id
            record_event(
                db,
                work_order,
                user,
                "assigned",
                from_value=old_name,
                to_value=assignee.display_name if assignee else None,
            )
            if assignee is not None:
                notify_order(db, work_order, template="assigned", user_ids=[assignee.id])
        changes.pop("assignee_id")

    for field in ENUM_FIELDS:
        if field in changes and changes[field] is not None:
            changes[field] = _enum_value(changes[field])
    for field in TEXT_FIELDS:
        if field in changes and changes[field] is not None:
            changes[field] = changes[field].strip()

    if "title" in changes and not changes["title"]:
        raise HTTPException(status_code=422, detail="标题不能为空")
    if "category_id" in changes:
        validate_category(db, changes["category_id"], work_order.property_id)
    if "reporter_department_id" in changes:
        validate_department(db, changes["reporter_department_id"])

    changed_fields = [
        field for field in changes if getattr(work_order, field) != changes[field]
    ]
    for field in changed_fields:
        setattr(work_order, field, changes[field])

    if changed_fields:
        if work_order.status not in {"closed", "canceled"} and (
            "priority" in changed_fields or "category_id" in changed_fields
        ):
            apply_sla(db, work_order, created_at=work_order.created_at)
        record_event(
            db,
            work_order,
            user,
            "updated",
            note="修改了：" + "、".join(FIELD_LABELS.get(field, field) for field in changed_fields),
        )

    if requested_status is not None:
        requested_status = _enum_value(requested_status)
        if requested_status != work_order.status:
            if requested_status not in LEGACY_STATUS_TRANSITIONS[work_order.status]:
                raise HTTPException(status_code=422, detail="不允许此工单状态流转")
            _apply_action(
                db,
                work_order,
                user,
                LEGACY_STATUS_ACTIONS[requested_status],
            )

    if not changed_fields and requested_status is None and "assignee_id" not in payload.model_fields_set:
        raise HTTPException(status_code=422, detail="没有提供可更新的字段")

    work_order.updated_at = utc_now()
    db.commit()
    db.refresh(work_order)
    background_tasks.add_task(deliver_pending_notifications)
    return work_order


@router.delete("/{work_order_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_work_order(
    work_order_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    if not can_manage_config(user):
        raise HTTPException(status_code=403, detail="只有管理员或工程主管可以删除工单")
    work_order = _load_order(db, work_order_id)
    if work_order is None:
        raise HTTPException(status_code=404, detail="工单不存在")
    now = utc_now()
    work_order.deleted_at = now
    work_order.deleted_by_id = user.id
    work_order.updated_at = now
    record_event(db, work_order, user, "deleted", note="工单已移入回收站")
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{work_order_id}/restore", response_model=WorkOrderResponse)
def restore_work_order(
    work_order_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> WorkOrder:
    if not can_manage_config(user):
        raise HTTPException(status_code=403, detail="只有管理员或工程主管可以恢复工单")
    work_order = _load_order(db, work_order_id, include_deleted=True)
    if work_order is None:
        raise HTTPException(status_code=404, detail="工单不存在")
    if work_order.deleted_at is None:
        raise HTTPException(status_code=409, detail="工单未删除")
    work_order.deleted_at = None
    work_order.deleted_by_id = None
    work_order.updated_at = utc_now()
    record_event(db, work_order, user, "restored", note="工单已从回收站恢复")
    db.commit()
    db.refresh(work_order)
    return work_order


@router.get("/{work_order_id}/comments", response_model=list[CommentResponse])
def list_comments(
    work_order_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[WorkOrderComment]:
    work_order = _get_visible_order(db, work_order_id, user)
    query = (
        select(WorkOrderComment)
        .where(WorkOrderComment.work_order_id == work_order.id)
        .order_by(WorkOrderComment.created_at.asc())
    )
    if not can_view_internal_comments(user):
        query = query.where(WorkOrderComment.is_internal.is_(False))
    return list(db.scalars(query))


@router.post(
    "/{work_order_id}/comments",
    response_model=CommentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_comment(
    work_order_id: str,
    payload: CommentCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> WorkOrderComment:
    work_order = _get_visible_order(db, work_order_id, user)
    if payload.is_internal and not can_view_internal_comments(user):
        raise HTTPException(status_code=403, detail="只有维修人员可以添加内部备注")
    content = payload.content.strip()
    if not content:
        raise HTTPException(status_code=422, detail="评论内容不能为空")
    comment = record_comment(
        db,
        work_order,
        user,
        content,
        is_internal=payload.is_internal,
    )
    now = utc_now()
    if can_manage_work_orders(user) and work_order.first_responded_at is None:
        work_order.first_responded_at = now
    work_order.updated_at = now
    record_event(
        db,
        work_order,
        user,
        "commented",
        note="添加了内部备注" if payload.is_internal else "添加了评论",
    )
    if not payload.is_internal:
        notify_order(
            db,
            work_order,
            template="commented",
            user_ids=[work_order.creator_id, work_order.assignee_id],
        )
    db.commit()
    db.refresh(comment)
    background_tasks.add_task(deliver_pending_notifications)
    return comment


@router.delete(
    "/{work_order_id}/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT
)
def delete_comment(
    work_order_id: str,
    comment_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    work_order = _get_visible_order(db, work_order_id, user)
    comment = db.get(WorkOrderComment, comment_id)
    if comment is None or comment.work_order_id != work_order.id:
        raise HTTPException(status_code=404, detail="评论不存在")
    if not can_manage_config(user) and comment.author_id != user.id:
        raise HTTPException(status_code=403, detail="只能删除本人评论")
    db.delete(comment)
    record_event(db, work_order, user, "comment_deleted", note="删除了一条评论")
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{work_order_id}/events", response_model=list[EventResponse])
def list_events(
    work_order_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[WorkOrderEvent]:
    work_order = _get_visible_order(db, work_order_id, user)
    return list(
        db.scalars(
            select(WorkOrderEvent)
            .where(WorkOrderEvent.work_order_id == work_order.id)
            .order_by(WorkOrderEvent.created_at.asc())
        )
    )


@router.get("/{work_order_id}/attachments", response_model=list[AttachmentResponse])
def list_attachments(
    work_order_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[Attachment]:
    work_order = _get_visible_order(db, work_order_id, user)
    return list(
        db.scalars(
            select(Attachment)
            .where(Attachment.work_order_id == work_order.id)
            .order_by(Attachment.created_at.asc())
        )
    )


@router.post(
    "/{work_order_id}/attachments",
    response_model=AttachmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_attachment(
    work_order_id: str,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    kind: AttachmentKind = Form(AttachmentKind.OTHER),
    comment_id: str | None = Form(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Attachment:
    work_order = _get_visible_order(db, work_order_id, user)
    if comment_id:
        comment = db.get(WorkOrderComment, comment_id)
        if comment is None or comment.work_order_id != work_order.id:
            raise HTTPException(status_code=422, detail="关联评论不存在")
    filename = (file.filename or "附件").strip().replace("\\", "/").split("/")[-1]
    filename = filename[:255] or "附件"
    content_type = (file.content_type or "application/octet-stream").lower()
    content = file.file.read(settings.max_upload_bytes + 1)
    storage_key, suffix, size, content_type = save_upload(filename, content_type, content)
    attachment = Attachment(
        work_order_id=work_order.id,
        comment_id=comment_id or None,
        uploaded_by_id=user.id,
        kind=_enum_value(kind),
        filename=filename,
        content_type=content_type,
        size_bytes=size,
        storage_key=storage_key,
    )
    try:
        db.add(attachment)
        work_order.updated_at = utc_now()
        record_event(db, work_order, user, "attachment_added", note=filename)
        notify_order(
            db,
            work_order,
            template="commented",
            user_ids=[work_order.creator_id, work_order.assignee_id],
        )
        db.commit()
    except Exception:
        db.rollback()
        delete_upload(storage_key)
        raise
    db.refresh(attachment)
    background_tasks.add_task(deliver_pending_notifications)
    return attachment


@router.get("/{work_order_id}/attachments/{attachment_id}/download")
def download_attachment(
    work_order_id: str,
    attachment_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> FileResponse:
    work_order = _get_visible_order(db, work_order_id, user)
    attachment = db.get(Attachment, attachment_id)
    if attachment is None or attachment.work_order_id != work_order.id:
        raise HTTPException(status_code=404, detail="附件不存在")
    if Path(attachment.storage_key).name != attachment.storage_key:
        raise HTTPException(status_code=404, detail="附件不存在")
    path = Path(settings.upload_dir) / attachment.storage_key
    if not path.is_file():
        raise HTTPException(status_code=404, detail="附件文件不存在")
    return FileResponse(
        path,
        media_type=attachment.content_type,
        filename=attachment.filename,
    )


@router.delete(
    "/{work_order_id}/attachments/{attachment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_attachment(
    work_order_id: str,
    attachment_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    work_order = _get_visible_order(db, work_order_id, user)
    attachment = db.get(Attachment, attachment_id)
    if attachment is None or attachment.work_order_id != work_order.id:
        raise HTTPException(status_code=404, detail="附件不存在")
    if not can_manage_config(user) and attachment.uploaded_by_id != user.id:
        raise HTTPException(status_code=403, detail="只能删除本人上传的附件")
    storage_key = attachment.storage_key
    db.delete(attachment)
    work_order.updated_at = utc_now()
    record_event(db, work_order, user, "attachment_deleted", note=attachment.filename)
    db.commit()
    delete_upload(storage_key)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


