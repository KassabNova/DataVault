"""E15 task 2b: «Firmada» / «Alterada» marks on single SKUs; a marked copy is its own SKU, so the unique index on
singles includes the marks. A database backup is taken first."""
import sqlalchemy as sa
from alembic import op

revision = "ff01b2c3d400"
down_revision = "fef0a1b2c300"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("sku", sa.Column("marks", sa.String(), nullable=False, server_default=""))
    op.drop_index("ux_sku_single", "sku")
    op.create_index("ux_sku_single", "sku", ["card_id", "condition", "language", "finish", "marks"], unique=True,
                    sqlite_where=sa.text("card_id IS NOT NULL"))


def downgrade() -> None:
    op.drop_index("ux_sku_single", "sku")
    op.create_index("ux_sku_single", "sku", ["card_id", "condition", "language", "finish"], unique=True,
                    sqlite_where=sa.text("card_id IS NOT NULL"))
    with op.batch_alter_table("sku") as b:
        b.drop_column("marks")
