"""E4 pricing and catalog schema

Revision ID: 6c3a1d9e2f40
Revises: 5b2f0c6e8a11
Create Date: 2026-12-12 06:45:00

Adds TCGCSV/TCGplayer columns to game, card_set and card; creates
catalog_product (sealed), current_price (8 values per subject/finish/source)
and tcgcsv_file (download state). Backfills card.tcgplayer_id for Riftbound
from external_ids.tcg_product_id.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "6c3a1d9e2f40"
down_revision: Union[str, None] = "5b2f0c6e8a11"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

GAMES = [
    # id, tcgcsv category, catalog source, price source
    ("mtg", 1, "scryfall", "scryfall"),
    ("riftbound", 89, "tcgcsv", "tcgcsv"),
    ("pokemon", 3, "adapter", "tcgcsv"),
    ("fab", 62, "adapter", "tcgcsv"),
    ("lorcana", 71, "adapter", "tcgcsv"),
    ("yugioh", 2, "adapter", "tcgcsv"),
    ("onepiece", 68, "adapter", "tcgcsv"),
    ("swu", 79, "adapter", "tcgcsv"),
]


def upgrade() -> None:
    op.add_column("game", sa.Column("tcgcsv_category_id", sa.Integer(), nullable=True))
    op.add_column("game", sa.Column("catalog_source", sa.String(), nullable=True))
    op.add_column("game", sa.Column("price_source", sa.String(), nullable=True))
    op.add_column("game", sa.Column("enabled_at", sa.DateTime(), nullable=True))

    op.add_column("card_set", sa.Column("tcgcsv_group_id", sa.Integer(), nullable=True))
    op.add_column("card_set", sa.Column("abbreviation", sa.String(), nullable=True))
    op.add_column("card_set", sa.Column("published_on", sa.String(), nullable=True))
    op.add_column("card_set", sa.Column("is_supplemental", sa.Boolean(), nullable=True))
    op.create_index("ix_card_set_tcgcsv_group", "card_set", ["game_id", "tcgcsv_group_id"], unique=True,
                    sqlite_where=sa.text("tcgcsv_group_id IS NOT NULL"))

    op.add_column("card", sa.Column("tcgplayer_id", sa.Integer(), nullable=True))
    op.add_column("card", sa.Column("tcgplayer_etched_id", sa.Integer(), nullable=True))
    op.add_column("card", sa.Column("delisted_at", sa.DateTime(), nullable=True))
    op.create_index("ix_card_tcgplayer_id", "card", ["game_id", "tcgplayer_id"], unique=True,
                    sqlite_where=sa.text("tcgplayer_id IS NOT NULL"))

    op.create_table(
        "catalog_product",
        sa.Column("id", sa.String(), primary_key=True),             # tcg:<productId>
        sa.Column("tcgplayer_id", sa.Integer(), nullable=False, unique=True),
        sa.Column("game_id", sa.String(), sa.ForeignKey("game.id"), nullable=False),
        sa.Column("set_id", sa.String(), sa.ForeignKey("card_set.id"), nullable=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("clean_name", sa.String(), nullable=True),
        sa.Column("product_type", sa.String(), nullable=False, server_default="unclassified"),
        sa.Column("product_type_override", sa.String(), nullable=True),
        sa.Column("upc", sa.String(), nullable=True),
        sa.Column("image_url", sa.String(), nullable=True),
        sa.Column("tcgplayer_url", sa.String(), nullable=True),
        sa.Column("modified_on", sa.String(), nullable=True),
        sa.Column("delisted_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
    )
    op.create_index("ix_catalog_product_game_set", "catalog_product", ["game_id", "set_id"])

    op.create_table(
        "current_price",
        sa.Column("subject_type", sa.String(), primary_key=True),   # card | product
        sa.Column("subject_id", sa.String(), primary_key=True),
        sa.Column("finish", sa.String(), primary_key=True),         # normal | foil | etched | none
        sa.Column("source", sa.String(), primary_key=True),         # tcgcsv | scryfall
        sa.Column("finish_label", sa.String(), nullable=True),      # raw subTypeName
        sa.Column("low_cents", sa.Integer(), nullable=True),
        sa.Column("mid_cents", sa.Integer(), nullable=True),
        sa.Column("high_cents", sa.Integer(), nullable=True),
        sa.Column("market_cents", sa.Integer(), nullable=True),
        sa.Column("prev_low_cents", sa.Integer(), nullable=True),
        sa.Column("prev_mid_cents", sa.Integer(), nullable=True),
        sa.Column("prev_high_cents", sa.Integer(), nullable=True),
        sa.Column("prev_market_cents", sa.Integer(), nullable=True),
        sa.Column("currency", sa.String(), nullable=False, server_default="USD"),
        sa.Column("fetched_at", sa.DateTime(), nullable=False),
        sa.Column("prev_fetched_at", sa.DateTime(), nullable=True),
        sa.Column("data_date", sa.String(), nullable=True),
        sa.Column("tcgcsv_group_id", sa.Integer(), nullable=True),
        sa.Column("stale", sa.Boolean(), nullable=False, server_default="0"),
    )
    op.create_index("ix_current_price_group", "current_price", ["tcgcsv_group_id"])

    op.create_table(
        "tcgcsv_file",
        sa.Column("game_id", sa.String(), sa.ForeignKey("game.id"), primary_key=True),
        sa.Column("group_id", sa.Integer(), primary_key=True),      # 0 = Groups.csv
        sa.Column("url", sa.String(), nullable=False),
        sa.Column("last_status", sa.String(), nullable=True),       # ok | failed | rejected
        sa.Column("last_ok_at", sa.DateTime(), nullable=True),
        sa.Column("last_ok_sha256", sa.String(), nullable=True),
        sa.Column("last_ok_rows", sa.Integer(), nullable=True),
        sa.Column("last_ok_bytes", sa.Integer(), nullable=True),
        sa.Column("last_error", sa.String(), nullable=True),
        sa.Column("last_http_status", sa.Integer(), nullable=True),
        sa.Column("data_date", sa.String(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
    )

    games = sa.table(
        "game", sa.column("id", sa.String()), sa.column("tcgcsv_category_id", sa.Integer()),
        sa.column("catalog_source", sa.String()), sa.column("price_source", sa.String()),
    )
    for gid, cat, catalog, price in GAMES:
        op.execute(games.update().where(games.c.id == gid).values(
            tcgcsv_category_id=cat, catalog_source=catalog, price_source=price))

    op.execute("""
        UPDATE card SET tcgplayer_id = CAST(json_extract(external_ids, '$.tcg_product_id') AS INTEGER)
        WHERE game_id = 'riftbound' AND json_extract(external_ids, '$.tcg_product_id') IS NOT NULL
    """)


def downgrade() -> None:
    op.drop_table("tcgcsv_file")
    op.drop_index("ix_current_price_group", "current_price")
    op.drop_table("current_price")
    op.drop_index("ix_catalog_product_game_set", "catalog_product")
    op.drop_table("catalog_product")
    op.drop_index("ix_card_tcgplayer_id", "card")
    op.drop_index("ix_card_set_tcgcsv_group", "card_set")
    with op.batch_alter_table("card") as b:
        b.drop_column("delisted_at")
        b.drop_column("tcgplayer_etched_id")
        b.drop_column("tcgplayer_id")
    with op.batch_alter_table("card_set") as b:
        b.drop_column("is_supplemental")
        b.drop_column("published_on")
        b.drop_column("abbreviation")
        b.drop_column("tcgcsv_group_id")
    with op.batch_alter_table("game") as b:
        b.drop_column("enabled_at")
        b.drop_column("price_source")
        b.drop_column("catalog_source")
        b.drop_column("tcgcsv_category_id")
