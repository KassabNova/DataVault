"""E17 price history: price_point (daily, change-only, 84 days), price_week, price_trend. A database backup is taken first."""
from alembic import op

revision = "ff34e5f6a700"
down_revision = "ff23d4e5f600"
branch_labels = None
depends_on = None

KEY = "subject_type TEXT NOT NULL, subject_id TEXT NOT NULL, finish TEXT NOT NULL, source TEXT NOT NULL"


def upgrade() -> None:
    op.execute(f"CREATE TABLE price_point ({KEY}, day TEXT NOT NULL, market_cents INTEGER NOT NULL, "
               "PRIMARY KEY (subject_type, subject_id, finish, source, day)) WITHOUT ROWID")
    op.execute("CREATE INDEX ix_price_point_source_day ON price_point (source, day)")
    op.execute(f"CREATE TABLE price_week ({KEY}, week TEXT NOT NULL, market_cents INTEGER NOT NULL, "
               "PRIMARY KEY (subject_type, subject_id, finish, source, week)) WITHOUT ROWID")
    op.execute(f"CREATE TABLE price_trend ({KEY}, market_cents INTEGER, d7_cents INTEGER, d28_cents INTEGER, "
               "d84_cents INTEGER, chg7_pct REAL, chg28_pct REAL, chg84_pct REAL, min84_cents INTEGER, max84_cents INTEGER, "
               "changed_on TEXT, PRIMARY KEY (subject_type, subject_id, finish, source)) WITHOUT ROWID")
    for w in (7, 28, 84):
        op.execute(f"CREATE INDEX ix_price_trend_chg{w} ON price_trend (source, chg{w}_pct)")


def downgrade() -> None:
    for t in ("price_trend", "price_week", "price_point"):
        op.execute(f"DROP TABLE IF EXISTS {t}")
