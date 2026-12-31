"""E7: image mirror tables, local image URL columns on card and catalog_product. A database backup is taken first."""
import sqlalchemy as sa
from alembic import op

revision = "ebd2e3f4a500"
down_revision = "eac1d2e3f400"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "image_asset",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("subject_type", sa.String(), nullable=False),
        sa.Column("subject_id", sa.String(), nullable=False),
        sa.Column("face", sa.String(), nullable=False, server_default="front"),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("game_id", sa.String()),
        sa.Column("source_url", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="pending"),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("game_rank", sa.Integer(), nullable=False, server_default="99"),
        sa.Column("current_version_id", sa.Integer()),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime()),
        sa.Column("last_error", sa.String()),
        sa.Column("last_http_status", sa.Integer()),
        sa.Column("last_checked_at", sa.DateTime()),
        sa.Column("etag", sa.String()),
        sa.Column("last_modified", sa.String()),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.UniqueConstraint("subject_type", "subject_id", "face", "source"),
    )
    op.create_index("ix_image_asset_queue", "image_asset", ["status", "priority", "game_rank", "next_attempt_at"])
    op.create_table(
        "image_version",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("asset_id", sa.Integer(), sa.ForeignKey("image_asset.id"), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("sha256", sa.String(), nullable=False),
        sa.Column("ext", sa.String(), nullable=False),
        sa.Column("bytes", sa.Integer(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("content_type", sa.String(), nullable=False),
        sa.Column("source_url", sa.String(), nullable=False),
        sa.Column("etag", sa.String()),
        sa.Column("last_modified", sa.String()),
        sa.Column("fetched_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("asset_id", "sha256"),
    )
    op.create_index("ix_image_version_asset_id", "image_version", ["asset_id"])
    op.create_index("ix_image_version_sha256", "image_version", ["sha256"])
    op.create_table(
        "image_variant",
        sa.Column("sha256", sa.String(), primary_key=True),
        sa.Column("variant", sa.String(), primary_key=True),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("bytes", sa.Integer(), nullable=False),
        sa.Column("definition_version", sa.Integer(), nullable=False),
        sa.Column("generated_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "image_placeholder",
        sa.Column("source", sa.String(), primary_key=True),
        sa.Column("sha256", sa.String(), primary_key=True),
        sa.Column("note", sa.String()),
        sa.Column("confirmed_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_table(
        "image_host",
        sa.Column("host", sa.String(), primary_key=True),
        sa.Column("paused_until", sa.DateTime()),
        sa.Column("pause_reason", sa.String()),
        sa.Column("consecutive_failures", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("backoff_level", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("card", sa.Column("local_thumb", sa.String()))
    op.add_column("card", sa.Column("local_normal", sa.String()))
    op.add_column("catalog_product", sa.Column("local_image", sa.String()))


def downgrade() -> None:
    with op.batch_alter_table("catalog_product") as b:
        b.drop_column("local_image")
    with op.batch_alter_table("card") as b:
        b.drop_column("local_normal")
        b.drop_column("local_thumb")
    for t in ("image_host", "image_placeholder", "image_variant", "image_version", "image_asset"):
        op.drop_table(t)
