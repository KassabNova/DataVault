"""E5 task 5: image score and decision reasons on scan_item."""
import sqlalchemy as sa
from alembic import op

revision = "d2b3c4d5e600"
down_revision = "d1a2b3c4e500"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("scan_item") as b:
        b.add_column(sa.Column("image_score", sa.Float))
        b.add_column(sa.Column("reasons", sa.String))


def downgrade() -> None:
    with op.batch_alter_table("scan_item") as b:
        b.drop_column("reasons")
        b.drop_column("image_score")
