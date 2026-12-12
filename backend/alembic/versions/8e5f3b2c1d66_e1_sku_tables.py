"""E1 SKU, stock, shift and POS line tables (additive)

Revision ID: 8e5f3b2c1d66
Revises: 7d4e2a1b9c55
Create Date: 2026-12-12 08:10:00

Creates the new E1 tables and seeds tax and SKU categories. It does not move
any data and does not touch inventory_item, product, sale, order or
trade_in: the old POS keeps working until the switch-over migration at
the end of E1 task 5, which drops the proof-of-concept data in those tables
(owner decision 2026-12-12) instead of copying it.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "8e5f3b2c1d66"
down_revision: Union[str, None] = "7d4e2a1b9c55"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NOW = sa.text("(CURRENT_TIMESTAMP)")

TAX_CATEGORIES = [
    ("iva16", "IVA 16 %", 1600, "add"),
    ("iva16_incl", "IVA 16 % incluido", 1600, "included"),
    ("tasa0", "Tasa 0 %", 0, "add"),
    ("exento", "Exento", 0, "add"),
]
SKU_CATEGORIES = [
    # id, name, default tax, tracked by default, sort
    ("single", "Cartas sueltas", "iva16", True, 10),
    ("sealed", "Producto sellado", "iva16", True, 20),
    ("board_game", "Juegos de mesa", "iva16", True, 30),
    ("accessory", "Accesorios", "iva16", True, 40),
    ("drink", "Bebidas", "iva16_incl", True, 50),
    ("snack", "Snacks", "iva16_incl", True, 60),
    ("food", "Comida", "iva16_incl", False, 70),
    ("service", "Servicios", "iva16", False, 80),
    ("event", "Eventos", "iva16", False, 90),
]


def upgrade() -> None:
    op.create_table(
        "tax_category",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("rate_bp", sa.Integer(), nullable=False),
        sa.Column("price_mode", sa.String(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default="1"),
        sa.CheckConstraint("rate_bp >= 0", name="ck_tax_rate"),
        sa.CheckConstraint("price_mode IN ('add', 'included')", name="ck_tax_mode"),
    )
    op.create_table(
        "sku_category",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("default_tax_category_id", sa.String(), sa.ForeignKey("tax_category.id"), nullable=False),
        sa.Column("tracked_default", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_table(
        "sku",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("code", sa.String(), nullable=False, unique=True),
        sa.Column("category_id", sa.String(), sa.ForeignKey("sku_category.id"), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("game_id", sa.String(), sa.ForeignKey("game.id"), nullable=True),
        sa.Column("card_id", sa.String(), sa.ForeignKey("card.id"), nullable=True),
        sa.Column("condition", sa.String(), nullable=True),
        sa.Column("language", sa.String(), nullable=True),
        sa.Column("finish", sa.String(), nullable=True),
        sa.Column("catalog_product_id", sa.String(), sa.ForeignKey("catalog_product.id"), nullable=True),
        sa.Column("tax_category_id", sa.String(), sa.ForeignKey("tax_category.id"), nullable=True),
        sa.Column("shelf_price_cents", sa.Integer(), nullable=True),
        sa.Column("cost_cents", sa.Integer(), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reserved_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tracked", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("low_stock_threshold", sa.Integer(), nullable=True),
        sa.Column("available_online", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("online_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("image_url", sa.String(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("quick_button", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("quick_sort", sa.Integer(), nullable=True),
        sa.Column("notes", sa.String(), nullable=True),
        sa.Column("legacy_ref", sa.String(), nullable=True, unique=True),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.CheckConstraint("reserved_quantity >= 0 AND reserved_quantity <= quantity", name="ck_sku_reserved"),
        sa.CheckConstraint("quantity >= 0", name="ck_sku_quantity"),
        sa.CheckConstraint("shelf_price_cents IS NULL OR shelf_price_cents >= 0", name="ck_sku_price"),
        sa.CheckConstraint("card_id IS NULL OR (condition IS NOT NULL AND language IS NOT NULL AND finish IS NOT NULL)",
                           name="ck_sku_single_fields"),
    )
    op.create_index("ux_sku_single", "sku", ["card_id", "condition", "language", "finish"], unique=True,
                    sqlite_where=sa.text("card_id IS NOT NULL"))
    op.create_index("ix_sku_category", "sku", ["category_id", "active"])
    op.create_index("ix_sku_catalog_product", "sku", ["catalog_product_id"])
    op.create_table(
        "sku_barcode",
        sa.Column("barcode", sa.String(), primary_key=True),
        sa.Column("sku_id", sa.Integer(), sa.ForeignKey("sku.id"), nullable=False),
    )
    op.create_table(
        "stock_movement",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("sku_id", sa.Integer(), sa.ForeignKey("sku.id"), nullable=False),
        sa.Column("delta", sa.Integer(), nullable=False),
        sa.Column("reserved_delta", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("quantity_after", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("ref_type", sa.String(), nullable=True),
        sa.Column("ref_id", sa.String(), nullable=True),
        sa.Column("unit_cost_cents", sa.Integer(), nullable=True),
        sa.Column("staff_user_id", sa.Integer(), nullable=True),
        sa.Column("note", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
    )
    op.create_index("ix_stock_movement_sku", "stock_movement", ["sku_id", "id"])
    op.create_table(
        "shift",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("status", sa.String(), nullable=False, server_default="open"),
        sa.Column("opened_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.Column("opened_by", sa.Integer(), nullable=True),
        sa.Column("opening_cash_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("closed_at", sa.DateTime(), nullable=True),
        sa.Column("closed_by", sa.Integer(), nullable=True),
        sa.Column("counted_cash_cents", sa.Integer(), nullable=True),
        sa.Column("expected_cash_cents", sa.Integer(), nullable=True),
        sa.Column("difference_cents", sa.Integer(), nullable=True),
        sa.Column("notes", sa.String(), nullable=True),
    )
    op.create_index("ux_shift_one_open", "shift", ["status"], unique=True, sqlite_where=sa.text("status = 'open'"))
    op.create_table(
        "cash_movement",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("shift_id", sa.Integer(), sa.ForeignKey("shift.id"), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("staff_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
    )
    op.create_table(
        "sale_line",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("sale_id", sa.Integer(), sa.ForeignKey("sale.id"), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("sku_id", sa.Integer(), sa.ForeignKey("sku.id"), nullable=True),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("category_id", sa.String(), sa.ForeignKey("sku_category.id"), nullable=False),
        sa.Column("game_id", sa.String(), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_shelf_cents", sa.Integer(), nullable=False),
        sa.Column("line_discount_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("ticket_discount_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_cents", sa.Integer(), nullable=False),
        sa.Column("tax_rate_bp", sa.Integer(), nullable=False),
        sa.Column("net_cents", sa.Integer(), nullable=False),
        sa.Column("tax_cents", sa.Integer(), nullable=False),
        sa.Column("unit_cost_cents", sa.Integer(), nullable=True),
        sa.Column("card_id", sa.String(), nullable=True),
        sa.Column("condition", sa.String(), nullable=True),
        sa.Column("finish", sa.String(), nullable=True),
        sa.CheckConstraint("net_cents + tax_cents = total_cents", name="ck_sale_line_tax"),
    )
    op.create_index("ix_sale_line_sale", "sale_line", ["sale_id"])
    op.create_table(
        "sale_payment",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("sale_id", sa.Integer(), sa.ForeignKey("sale.id"), nullable=False),
        sa.Column("method", sa.String(), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("tendered_cents", sa.Integer(), nullable=True),
        sa.Column("reference", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
    )
    op.create_table(
        "sale_return",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("sale_id", sa.Integer(), sa.ForeignKey("sale.id"), nullable=False),
        sa.Column("shift_id", sa.Integer(), sa.ForeignKey("shift.id"), nullable=True),
        sa.Column("staff_user_id", sa.Integer(), nullable=True),
        sa.Column("refund_method", sa.String(), nullable=False),
        sa.Column("refund_cents", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
    )
    op.create_table(
        "sale_return_line",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("return_id", sa.Integer(), sa.ForeignKey("sale_return.id"), nullable=False),
        sa.Column("sale_line_id", sa.Integer(), sa.ForeignKey("sale_line.id"), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("restock", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("total_cents", sa.Integer(), nullable=False),
        sa.Column("net_cents", sa.Integer(), nullable=False),
        sa.Column("tax_cents", sa.Integer(), nullable=False),
    )
    op.create_table(
        "order_line",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("order.id"), nullable=False),
        sa.Column("sku_id", sa.Integer(), sa.ForeignKey("sku.id"), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price_cents", sa.Integer(), nullable=False),
        sa.Column("picked", sa.Boolean(), nullable=False, server_default="0"),
    )

    tax = sa.table("tax_category", sa.column("id"), sa.column("name"), sa.column("rate_bp"), sa.column("price_mode"))
    op.bulk_insert(tax, [dict(id=i, name=n, rate_bp=r, price_mode=m) for i, n, r, m in TAX_CATEGORIES])
    cat = sa.table("sku_category", sa.column("id"), sa.column("name"), sa.column("default_tax_category_id"),
                   sa.column("tracked_default"), sa.column("sort"))
    op.bulk_insert(cat, [dict(id=i, name=n, default_tax_category_id=t, tracked_default=tr, sort=so)
                         for i, n, t, tr, so in SKU_CATEGORIES])


def downgrade() -> None:
    for name in ("order_line", "sale_return_line", "sale_return", "sale_payment", "sale_line", "cash_movement"):
        op.drop_table(name)
    op.drop_index("ux_shift_one_open", "shift")
    op.drop_table("shift")
    op.drop_index("ix_stock_movement_sku", "stock_movement")
    op.drop_table("stock_movement")
    op.drop_table("sku_barcode")
    for ix in ("ix_sku_catalog_product", "ix_sku_category", "ux_sku_single"):
        op.drop_index(ix, "sku")
    op.drop_table("sku")
    op.drop_table("sku_category")
    op.drop_table("tax_category")
