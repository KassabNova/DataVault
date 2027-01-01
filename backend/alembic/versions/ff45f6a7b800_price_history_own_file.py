"""E17: price history moves to its own SQLite file (history.db, attached as `hist`); drop the main-DB tables
created by ff34e5f6a700 (one day of data, refilled from the TCGCSV zips). A database backup is taken first."""
from alembic import op

revision = "ff45f6a7b800"
down_revision = "ff34e5f6a700"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for t in ("price_trend", "price_week", "price_point"):
        op.execute(f"DROP TABLE IF EXISTS {t}")


def downgrade() -> None:
    pass
