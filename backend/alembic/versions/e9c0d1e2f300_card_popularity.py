"""E4 task 5c: card popularity (score per card) and card views per day. A database backup is taken before migrating."""
import sqlalchemy as sa
from alembic import op

revision = "e9c0d1e2f300"
down_revision = "e8b9c0d1e200"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "card_view_day",
        sa.Column("card_id", sa.String(), primary_key=True),
        sa.Column("day", sa.String(), primary_key=True),
        sa.Column("views", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_table(
        "card_popularity",
        sa.Column("card_id", sa.String(), primary_key=True),
        sa.Column("game_id", sa.String(), nullable=False),
        sa.Column("date", sa.String(), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sales_30d", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("views_30d", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("moves_14d", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("moves_mask", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("data_date", sa.String()),
    )
    op.create_index("ix_card_popularity_game_score", "card_popularity", ["game_id", "score"])


def downgrade() -> None:
    op.drop_table("card_popularity")
    op.drop_table("card_view_day")
