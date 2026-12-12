"""E1 switch-over: drop proof-of-concept data and old stock tables, rebuild
sale / order / trade-in in the new shape

Revision ID: 9f6a4c3d2e77
Revises: 8e5f3b2c1d66
Create Date: 2026-12-12 08:40:00

Owner decision 2026-12-12: the existing stock, sales, orders, trade-ins, the
4 test tournaments and the test customer are proof-of-concept data. They are
deleted, not migrated. env.py backs the database up before this runs.

Untouched: card catalog, sets, prices (current_price, price_record), catalog
products, settings, jobs, scan sessions, games.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "9f6a4c3d2e77"
down_revision: Union[str, None] = "8e5f3b2c1d66"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NOW = sa.text("(CURRENT_TIMESTAMP)")


def upgrade() -> None:
    # 1. Proof-of-concept rows, children first. The new E1 tables are empty, but
    #    clear the ones that point at sale/order so the rebuild can't orphan them.
    for table in ("sale_return_line", "sale_return", "sale_payment", "sale_line", "order_line",
                  "sale_item", "order_item", "trade_in_item", "trade_in", "sale", '"order"',
                  "inventory_item", "product", "tournament_round", "tournament_player", "tournament", "customer"):
        op.execute(f"DELETE FROM {table}")

    # 2. Old stock and line tables are replaced by sku / sale_line / order_line.
    for table in ("sale_item", "order_item", "inventory_item", "product"):
        op.drop_table(table)

    # 3. Rebuild the headers (empty) in the new shape. sale_line, sale_payment,
    #    sale_return and order_line reference these ids; SQLite keeps the FKs by name.
    op.drop_table("trade_in_item")
    op.drop_table("trade_in")
    op.drop_table("sale")
    op.drop_table("order")

    op.create_table(
        "sale",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("number", sa.String(), nullable=False, unique=True),
        sa.Column("status", sa.String(), nullable=False, server_default="completed"),
        sa.Column("shift_id", sa.Integer(), sa.ForeignKey("shift.id"), nullable=True),
        sa.Column("staff_user_id", sa.Integer(), nullable=True),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customer.id"), nullable=True),
        sa.Column("order_id", sa.Integer(), nullable=True),
        sa.Column("subtotal_cents", sa.Integer(), nullable=False),
        sa.Column("discount_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("net_cents", sa.Integer(), nullable=False),
        sa.Column("tax_cents", sa.Integer(), nullable=False),
        sa.Column("total_cents", sa.Integer(), nullable=False),
        sa.Column("change_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("voided_at", sa.DateTime(), nullable=True),
        sa.Column("voided_by", sa.Integer(), nullable=True),
        sa.Column("void_reason", sa.String(), nullable=True),
        sa.Column("notes", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.CheckConstraint("status IN ('completed', 'voided')", name="ck_sale_status"),
        sa.CheckConstraint("net_cents + tax_cents = total_cents", name="ck_sale_tax"),
    )
    op.create_index("ix_sale_created", "sale", ["created_at"])
    op.create_table(
        "order",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customer.id"), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="pending"),
        sa.Column("subtotal_cents", sa.Integer(), nullable=False),
        sa.Column("total_cents", sa.Integer(), nullable=False),
        sa.Column("pickup_date", sa.String(), nullable=False),
        sa.Column("pickup_time", sa.String(), nullable=True),
        sa.Column("notes", sa.String(), nullable=True),
        sa.Column("payment_method", sa.String(), nullable=True),
        sa.Column("payment_status", sa.String(), nullable=False, server_default="pending"),
        sa.Column("sale_id", sa.Integer(), sa.ForeignKey("sale.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=NOW, nullable=False),
    )
    op.create_table(
        "trade_in",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customer.id"), nullable=True),
        sa.Column("payout_method", sa.String(), nullable=False),  # cash | credit
        sa.Column("total_payout_cents", sa.Integer(), nullable=False),
        sa.Column("staff_user_id", sa.Integer(), nullable=True),
        sa.Column("notes", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
    )
    op.create_table(
        "trade_in_item",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("trade_in_id", sa.Integer(), sa.ForeignKey("trade_in.id"), nullable=False),
        sa.Column("card_id", sa.String(), sa.ForeignKey("card.id"), nullable=False),
        sa.Column("sku_id", sa.Integer(), sa.ForeignKey("sku.id"), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("condition", sa.String(), nullable=False),
        sa.Column("language", sa.String(), nullable=False),
        sa.Column("finish", sa.String(), nullable=False),
        sa.Column("offered_price_cents", sa.Integer(), nullable=False),
    )


def downgrade() -> None:
    """Recreates the old tables EMPTY (the data was deleted on upgrade; restore
    data/backups/store-8e5f3b2c1d66-*.db to get it back)."""
    for t in ("trade_in_item", "trade_in", "order", "sale"):
        op.drop_table(t)
    F, I, S, B, D = sa.Float, sa.Integer, sa.String, sa.Boolean, sa.DateTime
    op.create_table("sale", sa.Column("id", I, primary_key=True), sa.Column("subtotal", F, nullable=False),
                    sa.Column("discount", F), sa.Column("tax", F), sa.Column("total", F, nullable=False),
                    sa.Column("payment_method", S, nullable=False), sa.Column("notes", S),
                    sa.Column("created_at", D, server_default=NOW, nullable=False))
    op.create_table("inventory_item", sa.Column("id", I, primary_key=True),
                    sa.Column("card_id", S, sa.ForeignKey("card.id"), nullable=False),
                    sa.Column("quantity", I, nullable=False), sa.Column("condition", S, nullable=False),
                    sa.Column("language", S, nullable=False), sa.Column("is_foil", B, nullable=False),
                    sa.Column("purchase_price", F), sa.Column("listed_price", F), sa.Column("notes", S),
                    sa.Column("added_at", D, server_default=NOW, nullable=False),
                    sa.Column("updated_at", D, server_default=NOW, nullable=False),
                    sa.Column("available_online", B, server_default="0", nullable=False),
                    sa.Column("online_quantity", I, server_default="0", nullable=False),
                    sa.UniqueConstraint("card_id", "condition", "language", "is_foil"))
    op.create_table("sale_item", sa.Column("id", I, primary_key=True),
                    sa.Column("sale_id", I, sa.ForeignKey("sale.id"), nullable=False),
                    sa.Column("inventory_item_id", I, sa.ForeignKey("inventory_item.id"), nullable=False),
                    sa.Column("quantity", I, nullable=False), sa.Column("unit_price", F, nullable=False),
                    sa.Column("condition", S, nullable=False))
    op.create_table("trade_in", sa.Column("id", I, primary_key=True), sa.Column("total_payout", F, nullable=False),
                    sa.Column("payment_method", S, nullable=False), sa.Column("notes", S),
                    sa.Column("created_at", D, server_default=NOW, nullable=False))
    op.create_table("trade_in_item", sa.Column("id", I, primary_key=True),
                    sa.Column("trade_in_id", I, sa.ForeignKey("trade_in.id"), nullable=False),
                    sa.Column("card_id", S, sa.ForeignKey("card.id"), nullable=False),
                    sa.Column("quantity", I, nullable=False), sa.Column("condition", S, nullable=False),
                    sa.Column("language", S, nullable=False), sa.Column("is_foil", B, nullable=False),
                    sa.Column("offered_price", F, nullable=False))
    op.create_table("product", sa.Column("id", I, primary_key=True), sa.Column("name", S, nullable=False),
                    sa.Column("game_id", S, sa.ForeignKey("game.id")), sa.Column("product_type", S, nullable=False),
                    sa.Column("sku", S, unique=True), sa.Column("barcode", S), sa.Column("msrp", F),
                    sa.Column("listed_price", F), sa.Column("quantity", I, nullable=False),
                    sa.Column("available_online", B, nullable=False), sa.Column("online_quantity", I, nullable=False),
                    sa.Column("image_url", S), sa.Column("description", S),
                    sa.Column("created_at", D, server_default=NOW, nullable=False))
    op.create_table("order", sa.Column("id", I, primary_key=True),
                    sa.Column("customer_id", I, sa.ForeignKey("customer.id"), nullable=False),
                    sa.Column("status", S, nullable=False), sa.Column("subtotal", F, nullable=False),
                    sa.Column("total", F, nullable=False), sa.Column("pickup_date", S, nullable=False),
                    sa.Column("pickup_time", S), sa.Column("notes", S), sa.Column("payment_method", S),
                    sa.Column("payment_status", S, nullable=False),
                    sa.Column("created_at", D, server_default=NOW, nullable=False),
                    sa.Column("updated_at", D, server_default=NOW, nullable=False))
    op.create_table("order_item", sa.Column("id", I, primary_key=True),
                    sa.Column("order_id", I, sa.ForeignKey("order.id"), nullable=False),
                    sa.Column("inventory_item_id", I, sa.ForeignKey("inventory_item.id")),
                    sa.Column("product_id", I, sa.ForeignKey("product.id")),
                    sa.Column("quantity", I, nullable=False), sa.Column("unit_price", F, nullable=False),
                    sa.Column("item_name", S, nullable=False))
