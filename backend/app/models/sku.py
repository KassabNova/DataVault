"""E1 SKU, stock, shift and POS line models (E1 design, "Data model").

The sale/order/trade-in headers keep their existing models during the
transition; their new cents columns are added in the database now and mapped
when the POS code switches over (E1 tasks 4-5)."""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class TaxCategory(Base):
    __tablename__ = "tax_category"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    rate_bp: Mapped[int] = mapped_column(Integer, nullable=False)
    price_mode: Mapped[str] = mapped_column(String, nullable=False)  # add | included
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class SkuCategory(Base):
    __tablename__ = "sku_category"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    default_tax_category_id: Mapped[str] = mapped_column(ForeignKey("tax_category.id"), nullable=False)
    tracked_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Sku(Base):
    __tablename__ = "sku"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str | None] = mapped_column(String, unique=True)   # E13: readable /producto/<slug>
    marks: Mapped[str] = mapped_column(String, nullable=False, default="", server_default="")  # E15: "signed", "altered" (comma list)
    code: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    category_id: Mapped[str] = mapped_column(ForeignKey("sku_category.id"), nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    game_id: Mapped[str | None] = mapped_column(ForeignKey("game.id"))
    card_id: Mapped[str | None] = mapped_column(ForeignKey("card.id"))
    condition: Mapped[str | None] = mapped_column(String)
    language: Mapped[str | None] = mapped_column(String)
    finish: Mapped[str | None] = mapped_column(String)
    catalog_product_id: Mapped[str | None] = mapped_column(ForeignKey("catalog_product.id"))
    tax_category_id: Mapped[str | None] = mapped_column(ForeignKey("tax_category.id"))
    shelf_price_cents: Mapped[int | None] = mapped_column(Integer)
    cost_cents: Mapped[int | None] = mapped_column(Integer)
    price_basis: Mapped[str | None] = mapped_column(String)   # market | cost (suggested price); NULL = market if any
    markup_bp: Mapped[int | None] = mapped_column(Integer)     # per-item markup; NULL = pricing rule / setting
    made_to_order: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)   # Taller: printed when ordered
    lead_time_days: Mapped[int | None] = mapped_column(Integer)
    subtype: Mapped[str | None] = mapped_column(String)        # Taller: inserto | organizador | pieza
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reserved_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tracked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    low_stock_threshold: Mapped[int | None] = mapped_column(Integer)
    available_online: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    online_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    image_url: Mapped[str | None] = mapped_column(String)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    quick_button: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    quick_sort: Mapped[int | None] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class SkuBarcode(Base):
    __tablename__ = "sku_barcode"

    barcode: Mapped[str] = mapped_column(String, primary_key=True)
    sku_id: Mapped[int] = mapped_column(ForeignKey("sku.id"), nullable=False)


class StockMovement(Base):
    __tablename__ = "stock_movement"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sku_id: Mapped[int] = mapped_column(ForeignKey("sku.id"), nullable=False)
    delta: Mapped[int] = mapped_column(Integer, nullable=False)
    reserved_delta: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quantity_after: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String, nullable=False)
    ref_type: Mapped[str | None] = mapped_column(String)
    ref_id: Mapped[str | None] = mapped_column(String)
    unit_cost_cents: Mapped[int | None] = mapped_column(Integer)
    staff_user_id: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Shift(Base):
    __tablename__ = "shift"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    status: Mapped[str] = mapped_column(String, nullable=False, default="open")
    opened_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    opened_by: Mapped[int | None] = mapped_column(Integer)
    opening_cash_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime)
    closed_by: Mapped[int | None] = mapped_column(Integer)
    counted_cash_cents: Mapped[int | None] = mapped_column(Integer)
    expected_cash_cents: Mapped[int | None] = mapped_column(Integer)
    difference_cents: Mapped[int | None] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(String)


class CashMovement(Base):
    __tablename__ = "cash_movement"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    shift_id: Mapped[int] = mapped_column(ForeignKey("shift.id"), nullable=False)
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String, nullable=False)
    staff_user_id: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class SaleLine(Base):
    __tablename__ = "sale_line"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sale_id: Mapped[int] = mapped_column(ForeignKey("sale.id"), nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    sku_id: Mapped[int | None] = mapped_column(ForeignKey("sku.id"))
    description: Mapped[str] = mapped_column(String, nullable=False)
    category_id: Mapped[str] = mapped_column(ForeignKey("sku_category.id"), nullable=False)
    game_id: Mapped[str | None] = mapped_column(String)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_shelf_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    line_discount_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ticket_discount_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    tax_rate_bp: Mapped[int] = mapped_column(Integer, nullable=False)
    net_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    tax_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost_cents: Mapped[int | None] = mapped_column(Integer)
    card_id: Mapped[str | None] = mapped_column(String)
    condition: Mapped[str | None] = mapped_column(String)
    finish: Mapped[str | None] = mapped_column(String)
    points_earned_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # E2, for proportional returns
    tournament_player_id: Mapped[int | None] = mapped_column(Integer)  # E3: entry fee line


class SalePayment(Base):
    __tablename__ = "sale_payment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sale_id: Mapped[int] = mapped_column(ForeignKey("sale.id"), nullable=False)
    method: Mapped[str] = mapped_column(String, nullable=False)  # cash | card | transfer | store_credit
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    tendered_cents: Mapped[int | None] = mapped_column(Integer)
    reference: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class SaleReturn(Base):
    __tablename__ = "sale_return"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sale_id: Mapped[int] = mapped_column(ForeignKey("sale.id"), nullable=False)
    shift_id: Mapped[int | None] = mapped_column(ForeignKey("shift.id"))
    staff_user_id: Mapped[int | None] = mapped_column(Integer)
    refund_method: Mapped[str] = mapped_column(String, nullable=False)
    refund_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class SaleReturnLine(Base):
    __tablename__ = "sale_return_line"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    return_id: Mapped[int] = mapped_column(ForeignKey("sale_return.id"), nullable=False)
    sale_line_id: Mapped[int] = mapped_column(ForeignKey("sale_line.id"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    restock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    total_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    net_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    tax_cents: Mapped[int] = mapped_column(Integer, nullable=False)


class OrderLine(Base):
    __tablename__ = "order_line"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("order.id"), nullable=False)
    sku_id: Mapped[int] = mapped_column(ForeignKey("sku.id"), nullable=False)
    description: Mapped[str] = mapped_column(String, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    picked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class PriceAlert(Base):
    """A SKU whose suggested price is past `price_alert_pct` from its shelf price (nightly price check)."""
    __tablename__ = "price_alert"

    sku_id: Mapped[int] = mapped_column(ForeignKey("sku.id"), primary_key=True)
    current_cents: Mapped[int | None] = mapped_column(Integer)
    suggested_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    diff_pct: Mapped[float | None] = mapped_column(Float)
    flag: Mapped[str] = mapped_column(String, nullable=False)
    checked_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class TallerRequest(Base):
    """A customer's request for a 3D-printed piece (E8 R7.3). Accepted quotes become an online order."""
    __tablename__ = "taller_request"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customer.id"), nullable=False)
    sku_id: Mapped[int | None] = mapped_column(ForeignKey("sku.id"))
    game: Mapped[str | None] = mapped_column(String)
    description: Mapped[str] = mapped_column(String, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    notes: Mapped[str | None] = mapped_column(String)
    photos: Mapped[str] = mapped_column(String, nullable=False, default="[]")
    status: Mapped[str] = mapped_column(String, nullable=False, default="new")
    quote_cents: Mapped[int | None] = mapped_column(Integer)
    lead_time_days: Mapped[int | None] = mapped_column(Integer)
    staff_reply: Mapped[str | None] = mapped_column(String)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("order.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class BoardGameInfo(Base):
    """Juegos de mesa catalog details (players, time, level, mechanics…) for one board-game SKU."""
    __tablename__ = "board_game_info"

    sku_id: Mapped[int] = mapped_column(ForeignKey("sku.id"), primary_key=True)
    language: Mapped[str | None] = mapped_column(String)
    min_players: Mapped[int | None] = mapped_column(Integer)
    max_players: Mapped[int | None] = mapped_column(Integer)
    min_minutes: Mapped[int | None] = mapped_column(Integer)
    max_minutes: Mapped[int | None] = mapped_column(Integer)
    level: Mapped[str | None] = mapped_column(String)
    min_age: Mapped[int | None] = mapped_column(Integer)
    game_type: Mapped[str | None] = mapped_column(String)
    mechanics: Mapped[str] = mapped_column(String, nullable=False, default="[]")
    themes: Mapped[str] = mapped_column(String, nullable=False, default="[]")
    occasions: Mapped[str] = mapped_column(String, nullable=False, default="[]")
    publisher: Mapped[str | None] = mapped_column(String)
    compare_at_cents: Mapped[int | None] = mapped_column(Integer)


class SkuCodeCounter(Base):
    __tablename__ = "sku_code_counter"
    prefix: Mapped[str] = mapped_column(String, primary_key=True)
    last: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
