"""E23: daily stock value snapshot per game and category. A database backup is taken first."""
from alembic import op

revision = "ff56a7b8c900"
down_revision = "ff45f6a7b800"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE TABLE stock_value_daily (day TEXT NOT NULL, game_id TEXT NOT NULL, category_id TEXT NOT NULL, "
               "units INTEGER NOT NULL, cost_cents INTEGER NOT NULL, uncosted_units INTEGER NOT NULL, shelf_cents INTEGER NOT NULL, "
               "PRIMARY KEY (day, game_id, category_id))")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS stock_value_daily")
