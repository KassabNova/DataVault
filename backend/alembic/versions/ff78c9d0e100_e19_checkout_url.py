"""E19: Checkout Pro — `payment.checkout_url` (Mercado Pago page the customer is sent to). A database backup is taken first."""
from alembic import op

revision = "ff78c9d0e100"
down_revision = "ff67b8c9d000"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE payment ADD COLUMN checkout_url TEXT")


def downgrade() -> None:
    op.execute("ALTER TABLE payment DROP COLUMN checkout_url")
