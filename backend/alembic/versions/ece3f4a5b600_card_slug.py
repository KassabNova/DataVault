"""Readable card URLs: card.slug (unique). `python -m scripts.fill_card_slugs` fills existing cards; the catalog
syncs fill new ones. A database backup is taken before migrating."""
import sqlalchemy as sa
from alembic import op

revision = "ece3f4a5b600"
down_revision = "ebd2e3f4a500"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("card", sa.Column("slug", sa.String()))
    op.create_index("ux_card_slug", "card", ["slug"], unique=True)


def downgrade() -> None:
    op.drop_index("ux_card_slug", table_name="card")
    with op.batch_alter_table("card") as b:
        b.drop_column("slug")
