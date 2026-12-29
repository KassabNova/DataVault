"""E0 task 4: last float money columns to integers.

tournament.entry_fee (MXN) -> entry_fee_cents; pricing_rule sell/buy
multipliers -> basis points (1.15 -> 11500). Values are rounded half-up.

Revision ID: a1c4e7f2b388
Revises: 9f6a4c3d2e77
"""
from alembic import op

revision = "a1c4e7f2b388"
down_revision = "9f6a4c3d2e77"
branch_labels = None
depends_on = None

# (table, old float column, new int column, scale, default)
COLUMNS = [
    ("tournament", "entry_fee", "entry_fee_cents", 100, 0),
    ("pricing_rule", "sell_multiplier", "sell_multiplier_bp", 10000, 11000),
    ("pricing_rule", "buy_multiplier", "buy_multiplier_bp", 10000, 6000),
]


def _convert(scale_up: bool):
    # Plain ALTER TABLE ADD/DROP COLUMN (SQLite 3.35+), not batch_alter_table:
    # the real store DB's tournament table was created by hand with
    # `DEFAULT "registration"`, which a batch table rebuild can't copy.
    for table, old, new, scale, default in COLUMNS:
        src, dst = (old, new) if scale_up else (new, old)
        kind = "INTEGER" if scale_up else "FLOAT"
        dflt = default if scale_up else default / scale
        op.execute(f"ALTER TABLE {table} ADD COLUMN {dst} {kind} NOT NULL DEFAULT {dflt}")
        if scale_up:
            # Half-up for non-negative values; these amounts are never negative.
            op.execute(f"UPDATE {table} SET {new} = CAST(ROUND(COALESCE({old}, 0) * {scale}) AS INTEGER)")
        else:
            op.execute(f"UPDATE {table} SET {old} = {new} * 1.0 / {scale}")
        op.execute(f"ALTER TABLE {table} DROP COLUMN {src}")


def upgrade():
    _convert(True)


def downgrade():
    _convert(False)
