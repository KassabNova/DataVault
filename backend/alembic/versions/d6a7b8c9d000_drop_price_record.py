"""E4 task 11 (D13): remove the old price pipeline.

Drops `price_record` (one row per fetch from Scryfall/TCGTracking; every game is priced in `current_price` now),
disables the legacy `price_sync` job (its run history stays), and clears the TCGCSV card prices of the games whose
finishes were split (Lorcana Holo/Cold Foil, FaB Rainbow/Cold Foil and editions, Pokémon and Yu-Gi-Oh editions):
the next TCGCSV sync writes them again under the new finishes. A database backup is taken before migrating."""
from alembic import op

revision = "d6a7b8c9d000"
down_revision = "d5f6a7b8c900"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP TABLE IF EXISTS price_record")
    op.execute("UPDATE job SET enabled = 0 WHERE name = 'price_sync'")
    op.execute("""DELETE FROM current_price WHERE source = 'tcgcsv' AND subject_type = 'card'
                  AND subject_id IN (SELECT id FROM card WHERE game_id IN ('lorcana', 'fab', 'pokemon', 'yugioh'))""")


def downgrade() -> None:
    """Recreates the table empty (its rows are gone; restore a backup to get them back)."""
    import sqlalchemy as sa
    op.create_table(
        "price_record",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("card_id", sa.String(), sa.ForeignKey("card.id"), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("currency", sa.String(), nullable=False),
        sa.Column("price_low", sa.Float()), sa.Column("price_mid", sa.Float()),
        sa.Column("price_high", sa.Float()), sa.Column("price_market", sa.Float()),
        sa.Column("fetched_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.execute("UPDATE job SET enabled = 1 WHERE name = 'price_sync'")
