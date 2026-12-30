"""Board game details for the Juegos de mesa catalog filters.

Revision ID: a4c7d8e9f700
Revises: f3b6c7d8e600
"""
import sqlalchemy as sa
from alembic import op

revision = "a4c7d8e9f700"
down_revision = "f3b6c7d8e600"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "board_game_info",
        sa.Column("sku_id", sa.Integer(), sa.ForeignKey("sku.id"), primary_key=True),
        sa.Column("language", sa.String()),          # es | en | es_en | multi
        sa.Column("min_players", sa.Integer()), sa.Column("max_players", sa.Integer()),
        sa.Column("min_minutes", sa.Integer()), sa.Column("max_minutes", sa.Integer()),
        sa.Column("level", sa.String()),             # ligero | medio | pesado | exigente
        sa.Column("min_age", sa.Integer()),
        sa.Column("game_type", sa.String()),         # base | expansion | edicion_especial
        sa.Column("mechanics", sa.String(), nullable=False, server_default="[]"),
        sa.Column("themes", sa.String(), nullable=False, server_default="[]"),
        sa.Column("occasions", sa.String(), nullable=False, server_default="[]"),
        sa.Column("publisher", sa.String()),
        sa.Column("compare_at_cents", sa.Integer()),  # price before the offer; set = "en oferta"
    )


def downgrade() -> None:
    op.drop_table("board_game_info")
