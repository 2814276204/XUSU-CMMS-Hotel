"""Add property branding fields.

Revision ID: 0003_branding
Revises: 0002_hotel_mvp
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_branding"
down_revision = "0002_hotel_mvp"
branch_labels = None
depends_on = None

BRANDING_COLUMNS = (
    ("app_title", 100),
    ("login_subtitle", 200),
    ("primary_color", 16),
    ("logo_storage_key", 255),
    ("favicon_storage_key", 255),
)


def upgrade() -> None:
    for column, length in BRANDING_COLUMNS:
        op.add_column("properties", sa.Column(column, sa.String(length=length), nullable=True))


def downgrade() -> None:
    for column, _ in reversed(BRANDING_COLUMNS):
        op.drop_column("properties", column)
