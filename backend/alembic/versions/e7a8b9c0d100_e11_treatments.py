"""E11 task 1: card treatment, treatment tags and print group; cached set symbol path.

Columns only. `python -m scripts.refresh_print_groups` fills treatment and print group for the existing cards
from what is already stored (no network); the daily TCGCSV and Scryfall syncs keep them current.
A database backup is taken before migrating."""
import sqlalchemy as sa
from alembic import op

revision = "e7a8b9c0d100"
down_revision = "d6a7b8c9d000"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # plain ADD COLUMN: no table rebuild of the 150k-row card table
    op.add_column("card", sa.Column("treatment", sa.String(), nullable=True))
    op.add_column("card", sa.Column("treatment_tags", sa.String(), nullable=True))
    op.add_column("card", sa.Column("print_group", sa.String(), nullable=True))
    op.create_index("ix_card_print_group", "card", ["game_id", "print_group"])
    op.add_column("card_set", sa.Column("icon_path", sa.String(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("card_set") as b:
        b.drop_column("icon_path")
    op.drop_index("ix_card_print_group", table_name="card")
    with op.batch_alter_table("card") as b:
        b.drop_column("print_group")
        b.drop_column("treatment_tags")
        b.drop_column("treatment")
