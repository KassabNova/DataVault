"""E6 tasks 5–6: stock counts and CSV import batches.

Revision ID: e5a2c3d4f800
Revises: d4f1b2c3e700
"""
import sqlalchemy as sa
from alembic import op

revision = "e5a2c3d4f800"
down_revision = "d4f1b2c3e700"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "stock_count",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("scope", sa.String(), nullable=False),  # JSON {category, game, set_id}
        sa.Column("status", sa.String(), nullable=False, server_default="open"),  # open | closed | cancelled
        sa.Column("started_by", sa.Integer()), sa.Column("closed_by", sa.Integer()),
        sa.Column("started_at", sa.DateTime(), server_default=sa.func.now()), sa.Column("closed_at", sa.DateTime()),
        sa.Column("summary", sa.String()),  # JSON, written at close
    )
    op.create_index("ix_stock_count_status", "stock_count", ["status"])
    op.create_table(
        "stock_count_line",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("count_id", sa.Integer(), sa.ForeignKey("stock_count.id"), nullable=False),
        sa.Column("sku_id", sa.Integer(), sa.ForeignKey("sku.id"), nullable=False),
        sa.Column("expected_qty", sa.Integer(), nullable=False),  # system quantity when counted
        sa.Column("counted_qty", sa.Integer(), nullable=False),
        sa.Column("counted_by", sa.Integer()), sa.Column("counted_at", sa.DateTime()),
        sa.Column("applied_delta", sa.Integer()),
        sa.UniqueConstraint("count_id", "sku_id", name="uq_stock_count_line"),
    )
    op.create_table(
        "import_batch",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("filename", sa.String(), nullable=False),
        sa.Column("format", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="preview"),  # preview | confirmed | cancelled
        sa.Column("rows", sa.String(), nullable=False),  # JSON list
        sa.Column("summary", sa.String()),
        sa.Column("created_by", sa.Integer()),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("confirmed_at", sa.DateTime()),
    )


def downgrade() -> None:
    op.drop_table("import_batch")
    op.drop_table("stock_count_line")
    op.drop_index("ix_stock_count_status", "stock_count")
    op.drop_table("stock_count")
