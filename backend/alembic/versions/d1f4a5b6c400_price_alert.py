"""Nightly price check results.

Revision ID: d1f4a5b6c400
Revises: c9e3f4a5b300
"""
import sqlalchemy as sa
from alembic import op

revision = "d1f4a5b6c400"
down_revision = "c9e3f4a5b300"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "price_alert",
        sa.Column("sku_id", sa.Integer(), sa.ForeignKey("sku.id"), primary_key=True),
        sa.Column("current_cents", sa.Integer()),
        sa.Column("suggested_cents", sa.Integer(), nullable=False),
        sa.Column("diff_pct", sa.Float()),
        sa.Column("flag", sa.String(), nullable=False),   # up | down | no_price
        sa.Column("checked_at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("price_alert")
