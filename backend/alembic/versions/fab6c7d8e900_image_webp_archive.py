"""D14: Scryfall originals kept as WebP 90; versions record the stored file's hash and the downloaded size.
A database backup is taken first."""
import sqlalchemy as sa
from alembic import op

revision = "fab6c7d8e900"
down_revision = "efa5b6c7d800"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("image_version", sa.Column("source_bytes", sa.Integer()))
    op.add_column("image_version", sa.Column("stored_sha256", sa.String()))


def downgrade() -> None:
    with op.batch_alter_table("image_version") as b:
        b.drop_column("stored_sha256")
        b.drop_column("source_bytes")
