"""E5 task 1: calibration_sample (labeled scans for evaluating and tuning recognition)."""
import sqlalchemy as sa
from alembic import op

revision = "d3c4d5e6f700"
down_revision = "d2b3c4d5e600"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "calibration_sample",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("game_id", sa.String, nullable=False, index=True),
        sa.Column("card_id", sa.String, nullable=False),
        sa.Column("image_path", sa.String, nullable=False),
        sa.Column("source", sa.String, nullable=False),          # review | batch | import
        sa.Column("scan_item_id", sa.Integer, unique=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("calibration_sample")
