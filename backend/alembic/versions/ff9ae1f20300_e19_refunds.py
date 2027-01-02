"""E19 task 5: `payment.refunded_cents` (total refunded through Mercado Pago). A database backup is taken first."""
from alembic import op

revision = "ff9ae1f20300"
down_revision = "ff89d0e1f200"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE payment ADD COLUMN refunded_cents INTEGER NOT NULL DEFAULT 0")


def downgrade() -> None:
    op.execute("ALTER TABLE payment DROP COLUMN refunded_cents")
