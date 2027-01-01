"""Sealed SKU codes carry the game (SE-MTG-000001); existing sealed SKUs recoded (nothing labeled yet).
A database backup is taken first."""
import sqlalchemy as sa
from alembic import op

revision = "ff23d4e5f600"
down_revision = "ff12c3d4e500"
branch_labels = None
depends_on = None

GAME = {"mtg": "MTG", "riftbound": "RB", "pokemon": "PKM", "onepiece": "OP", "lorcana": "LOR", "yugioh": "YGO",
        "swu": "SWU", "fab": "FAB"}


def upgrade() -> None:
    conn = op.get_bind()
    counters: dict[str, int] = {}
    for sid, game in conn.execute(sa.text("SELECT id, game_id FROM sku WHERE category_id = 'sealed' ORDER BY id")).all():
        p = f"SE-{GAME.get(game or '') or (game or 'X')[:3].upper()}" if game else "SE"
        counters[p] = counters.get(p, 0) + 1
        conn.execute(sa.text("UPDATE sku SET code = :c WHERE id = :i"), {"c": f"{p}-{counters[p]:06d}", "i": sid})
    conn.execute(sa.text("DELETE FROM sku_code_counter WHERE prefix LIKE 'SE%'"))
    for p, n in counters.items():
        conn.execute(sa.text("INSERT INTO sku_code_counter (prefix, last) VALUES (:p, :n)"), {"p": p, "n": n})


def downgrade() -> None:
    pass
