"""D13 (2026-12-30): Pokémon's catalog comes from TCGCSV like Riftbound. Drops the sets the old adapter
created (no cards were ever imported into them) so TCGCSV groups create a consistent set of sets."""
from alembic import op

revision = "d4e5f6a7b800"
down_revision = "d3c4d5e6f700"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE game SET catalog_source = 'tcgcsv', price_source = 'tcgcsv' WHERE id = 'pokemon'")
    op.execute("""DELETE FROM card_set WHERE game_id = 'pokemon' AND tcgcsv_group_id IS NULL
                  AND id NOT IN (SELECT set_id FROM card WHERE game_id = 'pokemon')
                  AND id NOT IN (SELECT set_id FROM catalog_product WHERE set_id IS NOT NULL)""")


def downgrade() -> None:
    op.execute("UPDATE game SET catalog_source = 'adapter' WHERE id = 'pokemon'")
