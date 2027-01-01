"""Readable SKU codes: 2-letter category prefix (+ game for cards) and a counter per prefix. Existing SKUs get a new
code in id order; the old codes are dropped (owner: nothing was labeled yet). A database backup is taken first."""
import sqlalchemy as sa
from alembic import op

revision = "ff12c3d4e500"
down_revision = "ff01b2c3d400"
branch_labels = None
depends_on = None

CATEGORY = {"single": "CA", "sealed": "SE", "board_game": "JM", "accessory": "AC", "hobby": "HO", "printed_3d": "TA",
            "drink": "BE", "snack": "SN", "food": "CO", "service": "SV", "event": "EV"}
GAME = {"mtg": "MTG", "riftbound": "RB", "pokemon": "PKM", "onepiece": "OP", "lorcana": "LOR", "yugioh": "YGO",
        "swu": "SWU", "fab": "FAB"}


def _prefix(cat, game):
    c = CATEGORY.get(cat or "", "OT")
    return f"{c}-{GAME.get(game or '') or (game or 'X')[:3].upper()}" if c == "CA" else c


def upgrade() -> None:
    op.create_table("sku_code_counter", sa.Column("prefix", sa.String(), primary_key=True),
                    sa.Column("last", sa.Integer(), nullable=False, server_default="0"))
    conn = op.get_bind()
    counters: dict[str, int] = {}
    for sid, code, cat, game in conn.execute(sa.text("SELECT id, code, category_id, game_id FROM sku ORDER BY id")).all():
        p = _prefix(cat, game)
        counters[p] = counters.get(p, 0) + 1
        conn.execute(sa.text("UPDATE sku SET code = :c WHERE id = :i"), {"c": f"{p}-{counters[p]:06d}", "i": sid})
    for p, n in counters.items():
        conn.execute(sa.text("INSERT INTO sku_code_counter (prefix, last) VALUES (:p, :n)"), {"p": p, "n": n})


def downgrade() -> None:
    op.execute("UPDATE sku SET code = 'S' || printf('%06d', id)")
    op.drop_table("sku_code_counter")
