"""E13 tasks 1, 2a: readable set and product URLs (card_set.slug, sku.slug), card.cost (the game's main number:
MTG mana value, Riftbound energy, Lorcana ink, One Piece / SWU cost, Pokémon HP). Backfill:
`python -m scripts.fill_card_slugs` (also fills set and product slugs and costs). A database backup is taken first."""
import sqlalchemy as sa
from alembic import op

revision = "edf4a5b6c700"
down_revision = "ece3f4a5b600"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("card_set", sa.Column("slug", sa.String()))
    op.create_index("ux_card_set_slug", "card_set", ["slug"], unique=True)
    op.add_column("sku", sa.Column("slug", sa.String()))
    op.create_index("ux_sku_slug", "sku", ["slug"], unique=True)
    op.add_column("card", sa.Column("cost", sa.Float()))
    op.create_index("ix_card_game_cost", "card", ["game_id", "cost"])


def downgrade() -> None:
    op.drop_index("ix_card_game_cost", table_name="card")
    op.drop_index("ux_sku_slug", table_name="sku")
    op.drop_index("ux_card_set_slug", table_name="card_set")
    with op.batch_alter_table("card") as b:
        b.drop_column("cost")
    with op.batch_alter_table("sku") as b:
        b.drop_column("slug")
    with op.batch_alter_table("card_set") as b:
        b.drop_column("slug")
