"""E19: `payment` table for Mercado Pago online payments (one row per attempt). A database backup is taken first."""
from alembic import op

revision = "ff67b8c9d000"
down_revision = "ff56a7b8c900"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        'CREATE TABLE payment (id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER NOT NULL REFERENCES "order"(id), '
        "provider TEXT NOT NULL DEFAULT 'mercadopago', idempotency_key TEXT NOT NULL UNIQUE, method TEXT NOT NULL, "
        "amount_cents INTEGER NOT NULL, mp_order_id TEXT UNIQUE, mp_payment_id TEXT, status TEXT NOT NULL DEFAULT 'new', "
        "status_detail TEXT, fee_cents INTEGER, expires_at DATETIME, ticket_url TEXT, reference TEXT, error TEXT, "
        "live_mode INTEGER, raw TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP)")
    op.execute("CREATE INDEX ix_payment_order_id ON payment (order_id)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS payment")
