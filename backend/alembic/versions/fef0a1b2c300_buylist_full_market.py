"""E14: «Buscamos» at full market (100 % cash, credit = cash). A database backup is taken first."""
import sqlalchemy as sa
from alembic import op

revision = "fef0a1b2c300"
down_revision = "fde9f0a1b200"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("buylist_wanted", sa.Column("full_market", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table("buylist_wanted") as b:
        b.drop_column("full_market")
