"""E19: `payment_event` — every Mercado Pago webhook we receive (signature result and body), for audit and replay.
A database backup is taken first."""
from alembic import op

revision = "ff89d0e1f200"
down_revision = "ff78c9d0e100"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE TABLE payment_event (id INTEGER PRIMARY KEY AUTOINCREMENT, received_at DATETIME DEFAULT CURRENT_TIMESTAMP, "
               "provider TEXT NOT NULL DEFAULT 'mercadopago', topic TEXT, action TEXT, data_id TEXT, request_id TEXT, "
               "signature_ok INTEGER NOT NULL, processed_at DATETIME, result TEXT, body TEXT)")
    op.execute("CREATE INDEX ix_payment_event_data_id ON payment_event (data_id)")
    op.execute("CREATE INDEX ix_payment_status ON payment (status)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_payment_status")
    op.execute("DROP TABLE IF EXISTS payment_event")
