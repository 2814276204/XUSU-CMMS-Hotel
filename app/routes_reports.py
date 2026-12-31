import csv
import io
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import get_db
from app.models import User, WorkOrder, as_utc
from app.schemas import (
    ReportBucket,
    ReportSummary,
    WorkOrderPriority,
    WorkOrderStatus,
)

router = APIRouter(prefix="/api/reports", tags=["报表"])

STATUS_LABELS = {
    "open": "待处理",
    "in_progress": "处理中",
    "pending": "挂起",
    "completed": "待验收",
    "closed": "已关闭",
    "canceled": "已取消",
}

PRIORITY_LABELS = {
    "low": "低",
    "medium": "中",
    "high": "高",
    "urgent": "紧急",
}

AREA_TYPE_LABELS = {
    "room": "客房",
    "public": "公共区域",
    "back_of_house": "后勤区域",
    "outdoor": "室外区域",
}

SOURCE_LABELS = {
    "manual": "手工创建",
    "phone": "电话报修",
    "qr_code": "扫码报修",
    "inspection": "巡检发现",
    "pms": "PMS",
    "other": "其他",
}


def _enum_value(value: object) -> object:
    return value.value if hasattr(value, "value") else value


def _require_report_role(user: User) -> None:
    if user.role not in {"admin", "engineering_manager", "department_manager"}:
        raise HTTPException(status_code=403, detail="没有查看报表的权限")


def _report_orders(
    db: Session,
    user: User,
    *,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    building: str | None = None,
    priority: WorkOrderPriority | None = None,
    status_filter: WorkOrderStatus | None = None,
    category_id: str | None = None,
) -> list[WorkOrder]:
    query = select(WorkOrder).where(WorkOrder.deleted_at.is_(None))
    if user.role == "department_manager":
        if user.department_id:
            query = query.where(
                or_(
                    WorkOrder.creator_id == user.id,
                    WorkOrder.reporter_department_id == user.department_id,
                )
            )
        else:
            query = query.where(WorkOrder.creator_id == user.id)
    elif user.role not in {"admin", "engineering_manager"}:
        query = query.where(WorkOrder.creator_id == user.id)
    if date_from is not None:
        query = query.where(WorkOrder.created_at >= date_from)
    if date_to is not None:
        query = query.where(WorkOrder.created_at <= date_to)
    if building:
        query = query.where(WorkOrder.building == building)
    if priority is not None:
        query = query.where(WorkOrder.priority == _enum_value(priority))
    if status_filter is not None:
        query = query.where(WorkOrder.status == _enum_value(status_filter))
    if category_id:
        query = query.where(WorkOrder.category_id == category_id)
    return list(db.scalars(query.order_by(WorkOrder.created_at.desc())))


def _buckets(counter: dict[str, int], label_map: dict[str, str] | None = None) -> list[ReportBucket]:
    items = sorted(counter.items(), key=lambda item: (-item[1], item[0]))
    return [
        ReportBucket(
            key=key,
            label=(label_map.get(key, key) if label_map else key),
            count=count,
        )
        for key, count in items
    ]


@router.get("/summary", response_model=ReportSummary)
def report_summary(
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    building: str | None = None,
    priority: WorkOrderPriority | None = None,
    status_filter: WorkOrderStatus | None = Query(default=None, alias="status"),
    category_id: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ReportSummary:
    _require_report_role(user)
    orders = _report_orders(
        db,
        user,
        date_from=date_from,
        date_to=date_to,
        building=building,
        priority=priority,
        status_filter=status_filter,
        category_id=category_id,
    )

    status_counts = {key: 0 for key in STATUS_LABELS}
    category_counts: dict[str, int] = {}
    department_counts: dict[str, int] = {}
    building_counts: dict[str, int] = {}
    priority_counts: dict[str, int] = {}

    resolution_minutes: list[float] = []
    ratings: list[int] = []
    overdue_response = 0
    overdue_resolution = 0
    closed_or_completed = 0
    accepted = 0

    for order in orders:
        status_counts[order.status] = status_counts.get(order.status, 0) + 1
        category_label = order.category_name or "未分类"
        category_counts[category_label] = category_counts.get(category_label, 0) + 1
        department_label = order.reporter_department_name or "未指定"
        department_counts[department_label] = department_counts.get(department_label, 0) + 1
        building_label = order.building or "未填写"
        building_counts[building_label] = building_counts.get(building_label, 0) + 1
        priority_counts[order.priority] = priority_counts.get(order.priority, 0) + 1
        if order.is_response_overdue:
            overdue_response += 1
        if order.is_resolution_overdue:
            overdue_resolution += 1
        finished = as_utc(order.completed_at) or as_utc(order.closed_at)
        created = as_utc(order.created_at)
        if finished is not None and created is not None:
            resolution_minutes.append((finished - created).total_seconds() / 60)
        if order.acceptance_rating is not None:
            ratings.append(order.acceptance_rating)
        if order.status in {"completed", "closed"}:
            closed_or_completed += 1
            if order.accepted_at is not None:
                accepted += 1

    total = len(orders)
    return ReportSummary(
        total=total,
        open=status_counts.get("open", 0),
        in_progress=status_counts.get("in_progress", 0),
        pending=status_counts.get("pending", 0),
        completed=status_counts.get("completed", 0),
        closed=status_counts.get("closed", 0),
        canceled=status_counts.get("canceled", 0),
        overdue_response=overdue_response,
        overdue_resolution=overdue_resolution,
        avg_resolution_minutes=(
            round(sum(resolution_minutes) / len(resolution_minutes), 2)
            if resolution_minutes
            else None
        ),
        avg_acceptance_rating=(
            round(sum(ratings) / len(ratings), 2) if ratings else None
        ),
        acceptance_rate=(
            round(accepted / closed_or_completed, 4)
            if closed_or_completed
            else None
        ),
        by_category=_buckets(category_counts),
        by_department=_buckets(department_counts),
        by_building=_buckets(building_counts),
        by_priority=_buckets(priority_counts, PRIORITY_LABELS),
    )


def _format_dt(value: datetime | None) -> str:
    if value is None:
        return ""
    return as_utc(value).strftime("%Y-%m-%d %H:%M")


@router.get("/export.csv")
def export_work_orders_csv(
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    building: str | None = None,
    priority: WorkOrderPriority | None = None,
    status_filter: WorkOrderStatus | None = Query(default=None, alias="status"),
    category_id: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    _require_report_role(user)
    orders = _report_orders(
        db,
        user,
        date_from=date_from,
        date_to=date_to,
        building=building,
        priority=priority,
        status_filter=status_filter,
        category_id=category_id,
    )
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "工单号",
            "标题",
            "状态",
            "优先级",
            "维修类别",
            "楼栋",
            "楼层",
            "房号",
            "区域类型",
            "位置说明",
            "报修部门",
            "报修人",
            "负责人",
            "来源",
            "影响程度",
            "报修房态",
            "创建时间",
            "首次响应时间",
            "完成时间",
            "关闭时间",
            "响应超时",
            "解决超时",
            "验收评分",
            "验收备注",
        ]
    )
    for order in orders:
        writer.writerow(
            [
                order.number,
                order.title,
                STATUS_LABELS.get(order.status, order.status),
                PRIORITY_LABELS.get(order.priority, order.priority),
                order.category_name or "",
                order.building or "",
                order.floor or "",
                order.room_no or "",
                AREA_TYPE_LABELS.get(order.area_type or "", order.area_type or ""),
                order.location_note or "",
                order.reporter_department_name or "",
                order.creator_name,
                order.assignee_name or "",
                SOURCE_LABELS.get(order.source, order.source),
                order.impact,
                order.room_status or "",
                _format_dt(order.created_at),
                _format_dt(order.first_responded_at),
                _format_dt(order.completed_at),
                _format_dt(order.closed_at),
                "是" if order.is_response_overdue else "否",
                "是" if order.is_resolution_overdue else "否",
                order.acceptance_rating if order.acceptance_rating is not None else "",
                order.acceptance_note or "",
            ]
        )
    content = "\ufeff" + buffer.getvalue()
    return Response(
        content=content.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="workorders.csv"'},
    )
