"""E5 task 8: locations (drawers, stacks, binders) and per-location stock for singles.

Revision ID: c6e9fa0b1900
Revises: b5d8e9fa0800
"""
import sqlalchemy as sa
from alembic import op

revision = "c6e9fa0b1900"
down_revision = "b5d8e9fa0800"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "location",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(), nullable=False),   # holding | drawer | stack | binder | case
        sa.Column("parent_id", sa.Integer(), sa.ForeignKey("location.id")),
        sa.Column("code", sa.String(), nullable=False, unique=True),
        sa.Column("label", sa.String()),
        sa.Column("game_id", sa.String()),
        sa.Column("tier", sa.String()),                   # binders: special | super
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()))
    op.create_table(
        "location_stock",
        sa.Column("location_id", sa.Integer(), sa.ForeignKey("location.id"), primary_key=True),
        sa.Column("sku_id", sa.Integer(), sa.ForeignKey("sku.id"), primary_key=True),
        sa.Column("qty", sa.Integer(), nullable=False))
    op.create_index("ix_location_stock_sku", "location_stock", ["sku_id"])
    conn = op.get_bind()
    conn.execute(sa.text("INSERT INTO location (kind, code, label, active) VALUES ('holding', 'SIN', 'Sin ubicar', 1)"))
    conn.execute(sa.text("INSERT INTO location_stock (location_id, sku_id, qty) SELECT (SELECT id FROM location WHERE code='SIN'), id, quantity "
                         "FROM sku WHERE category_id = 'single' AND tracked = 1 AND quantity > 0"))


def downgrade() -> None:
    op.drop_index("ix_location_stock_sku", "location_stock")
    op.drop_table("location_stock")
    op.drop_table("location")
