"""Add hotel MVP fields and tables.

Revision ID: 0002_hotel_mvp
Revises: 0001_initial
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_hotel_mvp"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "properties",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False, server_default="Asia/Shanghai"),
        sa.Column("business_day_start_hour", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_properties_code", "properties", ["code"], unique=True)

    op.create_table(
        "departments",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("property_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False, server_default="other"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["property_id"], ["properties.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("property_id", "code", name="uq_departments_property_code"),
    )

    op.create_table(
        "categories",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("property_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("default_priority", sa.String(length=16), nullable=True),
        sa.Column("default_team_id", sa.String(length=36), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["property_id"], ["properties.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["default_team_id"], ["departments.id"], ondelete="SET NULL"),
    )

    op.create_table(
        "sla_policies",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("property_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("priority", sa.String(length=16), nullable=True),
        sa.Column("category_id", sa.String(length=36), nullable=True),
        sa.Column("response_minutes", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("resolution_minutes", sa.Integer(), nullable=False, server_default="480"),
        sa.Column("escalate_role", sa.String(length=32), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["property_id"], ["properties.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["category_id"], ["categories.id"], ondelete="SET NULL"),
    )

    op.create_table(
        "rooms",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("property_id", sa.String(length=36), nullable=True),
        sa.Column("building", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("floor", sa.String(length=16), nullable=False, server_default=""),
        sa.Column("room_no", sa.String(length=32), nullable=False),
        sa.Column("area_type", sa.String(length=24), nullable=False, server_default="room"),
        sa.Column("qr_token", sa.String(length=64), nullable=False),
        sa.Column("room_status", sa.String(length=16), nullable=False, server_default="saleable"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("notes", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["property_id"], ["properties.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_rooms_qr_token", "rooms", ["qr_token"], unique=True)
    op.create_index("ix_rooms_room_no", "rooms", ["room_no"])

    op.add_column(
        "users",
        sa.Column("department_id", sa.String(length=36), nullable=True),
    )
    op.add_column("users", sa.Column("phone", sa.String(length=32), nullable=True))
    op.add_column("users", sa.Column("job_title", sa.String(length=100), nullable=True))
    op.add_column(
        "users",
        sa.Column("is_on_duty", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "users",
        sa.Column("language", sa.String(length=8), nullable=False, server_default="zh-CN"),
    )
    op.create_foreign_key(
        "fk_users_department_id", "users", "departments", ["department_id"], ["id"], ondelete="SET NULL"
    )
    op.alter_column("users", "role", existing_type=sa.String(length=16), type_=sa.String(length=24))
    op.drop_constraint("ck_users_role", "users", type_="check")
    op.create_check_constraint(
        "ck_users_role",
        "users",
        "role IN ('admin', 'engineering_manager', 'technician', 'requester', 'department_manager')",
    )

    op.add_column("work_orders", sa.Column("property_id", sa.String(length=36), nullable=True))
    op.add_column("work_orders", sa.Column("building", sa.String(length=32), nullable=True))
    op.add_column("work_orders", sa.Column("floor", sa.String(length=16), nullable=True))
    op.add_column("work_orders", sa.Column("room_no", sa.String(length=32), nullable=True))
    op.add_column("work_orders", sa.Column("area_type", sa.String(length=24), nullable=True))
    op.add_column("work_orders", sa.Column("location_note", sa.String(length=200), nullable=True))
    op.add_column("work_orders", sa.Column("category_id", sa.String(length=36), nullable=True))
    op.add_column(
        "work_orders",
        sa.Column("source", sa.String(length=24), nullable=False, server_default="manual"),
    )
    op.add_column("work_orders", sa.Column("reporter_department_id", sa.String(length=36), nullable=True))
    op.add_column(
        "work_orders",
        sa.Column("impact", sa.String(length=16), nullable=False, server_default="none"),
    )
    op.add_column("work_orders", sa.Column("room_status", sa.String(length=16), nullable=True))
    op.add_column("work_orders", sa.Column("sla_policy_id", sa.String(length=36), nullable=True))
    op.add_column("work_orders", sa.Column("response_due_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("work_orders", sa.Column("resolution_due_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("work_orders", sa.Column("first_responded_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("work_orders", sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("work_orders", sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("work_orders", sa.Column("cancel_reason", sa.String(length=200), nullable=True))
    op.add_column(
        "work_orders",
        sa.Column("reopen_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("work_orders", sa.Column("acceptance_rating", sa.Integer(), nullable=True))
    op.add_column("work_orders", sa.Column("acceptance_note", sa.String(length=500), nullable=True))
    op.add_column("work_orders", sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("work_orders", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("work_orders", sa.Column("deleted_by_id", sa.String(length=36), nullable=True))
    for column, target, ondelete in (
        ("property_id", "properties", "SET NULL"),
        ("category_id", "categories", "SET NULL"),
        ("reporter_department_id", "departments", "SET NULL"),
        ("sla_policy_id", "sla_policies", "SET NULL"),
        ("deleted_by_id", "users", "SET NULL"),
    ):
        op.create_foreign_key(
            f"fk_work_orders_{column}",
            "work_orders",
            target,
            [column],
            ["id"],
            ondelete=ondelete,
        )
    op.drop_constraint("ck_work_orders_status", "work_orders", type_="check")
    op.create_check_constraint(
        "ck_work_orders_status",
        "work_orders",
        "status IN ('open', 'in_progress', 'pending', 'completed', 'closed', 'canceled')",
    )
    op.create_index(
        "ix_work_orders_property_status_created",
        "work_orders",
        ["property_id", "status", "created_at"],
    )
    op.create_index("ix_work_orders_room_no", "work_orders", ["room_no"])
    op.create_index("ix_work_orders_category_id", "work_orders", ["category_id"])
    op.create_index("ix_work_orders_resolution_due_at", "work_orders", ["resolution_due_at"])

    op.create_table(
        "work_order_comments",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("work_order_id", sa.String(length=36), nullable=False),
        sa.Column("author_id", sa.String(length=36), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("is_internal", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["work_order_id"], ["work_orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index(
        "ix_work_order_comments_work_order_id", "work_order_comments", ["work_order_id"]
    )

    op.create_table(
        "work_order_events",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("work_order_id", sa.String(length=36), nullable=False),
        sa.Column("actor_id", sa.String(length=36), nullable=True),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("from_value", sa.Text(), nullable=True),
        sa.Column("to_value", sa.Text(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["work_order_id"], ["work_orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index(
        "ix_work_order_events_work_order_id", "work_order_events", ["work_order_id"]
    )

    op.create_table(
        "attachments",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("work_order_id", sa.String(length=36), nullable=False),
        sa.Column("comment_id", sa.String(length=36), nullable=True),
        sa.Column("uploaded_by_id", sa.String(length=36), nullable=True),
        sa.Column("kind", sa.String(length=16), nullable=False, server_default="other"),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("storage_key", sa.String(length=500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["work_order_id"], ["work_orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["comment_id"], ["work_order_comments.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["uploaded_by_id"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_attachments_work_order_id", "attachments", ["work_order_id"])

    op.create_table(
        "notifications",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("work_order_id", sa.String(length=36), nullable=True),
        sa.Column("channel", sa.String(length=16), nullable=False, server_default="email"),
        sa.Column("template", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["work_order_id"], ["work_orders.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_notifications_status", "notifications", ["status"])


def downgrade() -> None:
    op.drop_index("ix_notifications_status", table_name="notifications")
    op.drop_table("notifications")
    op.drop_index("ix_attachments_work_order_id", table_name="attachments")
    op.drop_table("attachments")
    op.drop_index("ix_work_order_events_work_order_id", table_name="work_order_events")
    op.drop_table("work_order_events")
    op.drop_index("ix_work_order_comments_work_order_id", table_name="work_order_comments")
    op.drop_table("work_order_comments")
    for name in (
        "ix_work_orders_resolution_due_at",
        "ix_work_orders_category_id",
        "ix_work_orders_room_no",
        "ix_work_orders_property_status_created",
    ):
        op.drop_index(name, table_name="work_orders")
    op.drop_constraint("ck_work_orders_status", "work_orders", type_="check")
    op.create_check_constraint(
        "ck_work_orders_status",
        "work_orders",
        "status IN ('open', 'in_progress', 'pending', 'closed')",
    )
    for column in (
        "deleted_by_id",
        "sla_policy_id",
        "reporter_department_id",
        "category_id",
        "property_id",
    ):
        op.drop_constraint(f"fk_work_orders_{column}", "work_orders", type_="foreignkey")
    for column in (
        "deleted_by_id",
        "deleted_at",
        "accepted_at",
        "acceptance_note",
        "acceptance_rating",
        "reopen_count",
        "cancel_reason",
        "closed_at",
        "completed_at",
        "first_responded_at",
        "resolution_due_at",
        "response_due_at",
        "sla_policy_id",
        "room_status",
        "impact",
        "reporter_department_id",
        "source",
        "category_id",
        "location_note",
        "area_type",
        "room_no",
        "floor",
        "building",
        "property_id",
    ):
        op.drop_column("work_orders", column)

    op.drop_constraint("ck_users_role", "users", type_="check")
    op.create_check_constraint("ck_users_role", "users", "role IN ('admin', 'technician', 'requester')")
    op.alter_column("users", "role", existing_type=sa.String(length=24), type_=sa.String(length=16))
    op.drop_constraint("fk_users_department_id", "users", type_="foreignkey")
    for column in ("language", "is_on_duty", "job_title", "phone", "department_id"):
        op.drop_column("users", column)

    op.drop_index("ix_rooms_room_no", table_name="rooms")
    op.drop_index("ix_rooms_qr_token", table_name="rooms")
    op.drop_table("rooms")
    op.drop_table("sla_policies")
    op.drop_table("categories")
    op.drop_table("departments")
    op.drop_index("ix_properties_code", table_name="properties")
    op.drop_table("properties")
