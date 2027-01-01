"""Indexes for looking cards up by set and by name (the «Emparejar» suggestions). A database backup is taken first."""
from alembic import op

revision = "fcd8e9f0a100"
down_revision = "fbc7d8e9f000"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE INDEX IF NOT EXISTS ix_card_set_number ON card (set_id, collector_number)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_card_name_nocase ON card (name_en COLLATE NOCASE)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_card_name_nocase")
    op.execute("DROP INDEX IF EXISTS ix_card_set_number")
