"""E5 task 9: scan_batch and scan_item."""
import sqlalchemy as sa
from alembic import op

revision = "d1a2b3c4e500"
down_revision = "c6e9fa0b1900"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "scan_batch",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("status", sa.String, nullable=False, server_default="open"),
        sa.Column("kind", sa.String, nullable=False, server_default="intake"),
        sa.Column("game_id", sa.String, sa.ForeignKey("game.id"), nullable=False),
        sa.Column("condition", sa.String, nullable=False, server_default="NM"),
        sa.Column("language", sa.String, nullable=False, server_default="en"),
        sa.Column("finish", sa.String, nullable=False, server_default="normal"),
        sa.Column("expected_count", sa.Integer),
        sa.Column("notes", sa.String),
        sa.Column("created_by", sa.Integer),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("closed_at", sa.DateTime),
    )
    op.create_table(
        "scan_item",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("batch_id", sa.Integer, sa.ForeignKey("scan_batch.id"), nullable=False, index=True),
        sa.Column("seq", sa.Integer, nullable=False),
        sa.Column("file_path", sa.String, nullable=False),
        sa.Column("original_name", sa.String, nullable=False),
        sa.Column("status", sa.String, nullable=False, server_default="pending"),
        sa.Column("decision", sa.String),
        sa.Column("set_code", sa.String),
        sa.Column("number", sa.String),
        sa.Column("ocr_text", sa.String),
        sa.Column("candidates", sa.String),
        sa.Column("card_id", sa.String),
        sa.Column("condition", sa.String),
        sa.Column("language", sa.String),
        sa.Column("finish", sa.String),
        sa.Column("removed", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("error", sa.String),
        sa.Column("timings_ms", sa.Integer),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("recognized_at", sa.DateTime),
        sa.UniqueConstraint("batch_id", "seq", name="uq_scan_item_seq"),
    )


def downgrade() -> None:
    op.drop_table("scan_item")
    op.drop_table("scan_batch")
