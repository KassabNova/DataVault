"""D13 (2026-12-30): Lorcana, One Piece, Yu-Gi-Oh, FaB and SWU move to TCGCSV catalogs.

The cards the old adapters imported are deleted (with their names, search entries, hashes and old prices);
TCGCSV recreates them from its products on the next sync. The owner confirmed all stock is test data, but
none of these games has stock: if a SKU points at one of these cards the migration stops instead of
deleting it. Sets TCGCSV already linked (tcgcsv_group_id) are kept and reused; the rest are dropped when empty."""
import sqlalchemy as sa
from alembic import op

revision = "d5f6a7b8c900"
down_revision = "d4e5f6a7b800"
branch_labels = None
depends_on = None

GAMES = ("lorcana", "onepiece", "yugioh", "fab", "swu")
IN = "(" + ",".join(f"'{g}'" for g in GAMES) + ")"
CARDS = f"(SELECT id FROM card WHERE game_id IN {IN})"


def _has(conn, table: str) -> bool:
    return conn.execute(sa.text("SELECT 1 FROM sqlite_master WHERE name = :t"), {"t": table}).first() is not None


def upgrade() -> None:
    conn = op.get_bind()
    n = conn.execute(sa.text(f"SELECT count(*) FROM sku WHERE card_id IN {CARDS}")).scalar()
    if n:
        raise RuntimeError(f"{n} productos (SKU) usan cartas de {', '.join(GAMES)}: bórralos antes de cambiar el catálogo")
    for table, col in (("card_search", "card_id"), ("card_hash", "card_id"), ("card_name", "card_id"), ("price_record", "card_id"),
                       ("trade_in_item", "card_id"), ("buylist_exclusion", "card_id"), ("pricing_rule", "card_id")):
        if _has(conn, table):
            conn.execute(sa.text(f"DELETE FROM {table} WHERE {col} IN {CARDS}"))
    conn.execute(sa.text(f"DELETE FROM current_price WHERE subject_type = 'card' AND subject_id IN {CARDS}"))
    conn.execute(sa.text(f"DELETE FROM card WHERE game_id IN {IN}"))
    conn.execute(sa.text(f"""DELETE FROM card_set WHERE game_id IN {IN} AND tcgcsv_group_id IS NULL
                             AND id NOT IN (SELECT set_id FROM catalog_product WHERE set_id IS NOT NULL)"""))
    conn.execute(sa.text(f"UPDATE game SET catalog_source = 'tcgcsv', price_source = 'tcgcsv' WHERE id IN {IN}"))


def downgrade() -> None:
    op.execute(f"UPDATE game SET catalog_source = 'adapter' WHERE id IN {IN}")
