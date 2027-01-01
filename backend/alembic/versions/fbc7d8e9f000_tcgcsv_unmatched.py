"""TCGCSV singles with no catalog card, for the «Emparejar» review page. A database backup is taken first."""
import sqlalchemy as sa
from alembic import op

revision = "fbc7d8e9f000"
down_revision = "fab6c7d8e900"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tcgcsv_unmatched",
        sa.Column("tcgplayer_id", sa.Integer(), primary_key=True),
        sa.Column("game_id", sa.String(), nullable=False),
        sa.Column("group_id", sa.Integer(), nullable=False),
        sa.Column("set_id", sa.String()),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("number", sa.String()),
        sa.Column("rarity", sa.String()),
        sa.Column("image_url", sa.String()),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="open"),
        sa.Column("card_id", sa.String()),
        sa.Column("etched", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("decided_by", sa.String()),
        sa.Column("decided_at", sa.DateTime()),
        sa.Column("last_seen", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_tcgcsv_unmatched_game_id", "tcgcsv_unmatched", ["game_id"])
    op.create_index("ix_tcgcsv_unmatched_group_id", "tcgcsv_unmatched", ["group_id"])


def downgrade() -> None:
    op.drop_index("ix_tcgcsv_unmatched_group_id", "tcgcsv_unmatched")
    op.drop_index("ix_tcgcsv_unmatched_game_id", "tcgcsv_unmatched")
    op.drop_table("tcgcsv_unmatched")
