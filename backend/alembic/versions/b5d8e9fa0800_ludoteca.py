"""E10 Ludoteca: library games, copies, visits and loans.

Revision ID: b5d8e9fa0800
Revises: a4c7d8e9f700
"""
import sqlalchemy as sa
from alembic import op

revision = "b5d8e9fa0800"
down_revision = "a4c7d8e9f700"
branch_labels = None
depends_on = None


def _ts():
    return [sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now())]


def upgrade() -> None:
    op.create_table(
        "library_game",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(), nullable=False), sa.Column("slug", sa.String(), nullable=False, unique=True),
        sa.Column("cover_url", sa.String()), sa.Column("summary", sa.String()), sa.Column("description_md", sa.String()),
        sa.Column("players_min", sa.Integer()), sa.Column("players_max", sa.Integer()),
        sa.Column("players_best", sa.String(), nullable=False, server_default="[]"),
        sa.Column("minutes_min", sa.Integer()), sa.Column("minutes_max", sa.Integer()), sa.Column("age_min", sa.Integer()),
        sa.Column("complexity", sa.Float()), sa.Column("text_dependence", sa.String()),   # none | some | heavy
        sa.Column("tags", sa.String(), nullable=False, server_default="[]"),
        sa.Column("bgg_id", sa.Integer()), sa.Column("sale_sku_id", sa.Integer(), sa.ForeignKey("sku.id")),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()), *_ts())
    op.create_table(
        "library_copy",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("game_id", sa.Integer(), sa.ForeignKey("library_game.id"), nullable=False),
        sa.Column("code", sa.String(), nullable=False, unique=True),
        sa.Column("language", sa.String(), nullable=False, server_default="es"),   # es | en | multi | other
        sa.Column("edition", sa.String()), sa.Column("condition_notes", sa.String()), sa.Column("shelf", sa.String()),
        sa.Column("status", sa.String(), nullable=False, server_default="available"),
        sa.Column("acquired_at", sa.Date()), sa.Column("retired_at", sa.DateTime()), *_ts())
    op.create_table(
        "library_visit",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("date", sa.Date(), nullable=False), sa.Column("table_label", sa.String()),
        sa.Column("people", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customer.id")), sa.Column("sale_id", sa.Integer(), sa.ForeignKey("sale.id")),
        sa.Column("opened_at", sa.DateTime(), server_default=sa.func.now()), sa.Column("closed_at", sa.DateTime()),
        sa.Column("notes", sa.String()))
    op.create_table(
        "library_loan",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("visit_id", sa.Integer(), sa.ForeignKey("library_visit.id"), nullable=False),
        sa.Column("copy_id", sa.Integer(), sa.ForeignKey("library_copy.id"), nullable=False),
        sa.Column("out_at", sa.DateTime(), server_default=sa.func.now()), sa.Column("back_at", sa.DateTime()),
        sa.Column("returned_complete", sa.Boolean()), sa.Column("return_note", sa.String()), sa.Column("staff_user_id", sa.Integer()))
    op.create_index("ux_library_loan_open", "library_loan", ["copy_id"], unique=True, sqlite_where=sa.text("back_at IS NULL"))


def downgrade() -> None:
    op.drop_index("ux_library_loan_open", "library_loan")
    for t in ("library_loan", "library_visit", "library_copy", "library_game"):
        op.drop_table(t)
