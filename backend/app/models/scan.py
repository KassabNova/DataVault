from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class ScanSession(Base):
    __tablename__ = "scan_session"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    ended_at: Mapped[datetime | None] = mapped_column(DateTime)
    cards_scanned: Mapped[int] = mapped_column(Integer, default=0)
    cards_added: Mapped[int] = mapped_column(Integer, default=0)


class TradeIn(Base):
    """A buylist ticket (E6 R2): a draft while staff price the pile, then
    accepted (stock received, payout made) or cancelled."""
    __tablename__ = "trade_in"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    status: Mapped[str] = mapped_column(String, nullable=False, default="draft")  # draft | accepted | cancelled
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customer.id"))
    seller_name: Mapped[str | None] = mapped_column(String)  # walk-in seller without an account
    payout_method: Mapped[str] = mapped_column(String, nullable=False, default="cash")  # cash | transfer | credit
    payout_reference: Mapped[str | None] = mapped_column(String)
    cash_offer_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    credit_offer_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_payout_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # what was paid
    shift_id: Mapped[int | None] = mapped_column(ForeignKey("shift.id"))
    cash_movement_id: Mapped[int | None] = mapped_column(Integer)
    staff_user_id: Mapped[int | None] = mapped_column(Integer)
    accepted_by: Mapped[int | None] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime)
    quote_id: Mapped[int | None] = mapped_column(Integer)          # E14: opened from an online quote


class TradeInItem(Base):
    __tablename__ = "trade_in_item"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trade_in_id: Mapped[int] = mapped_column(ForeignKey("trade_in.id"), nullable=False)
    card_id: Mapped[str] = mapped_column(ForeignKey("card.id"), nullable=False)
    sku_id: Mapped[int | None] = mapped_column(ForeignKey("sku.id"))
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    condition: Mapped[str] = mapped_column(String, nullable=False)
    language: Mapped[str] = mapped_column(String, nullable=False)
    finish: Mapped[str] = mapped_column(String, nullable=False)
    offered_price_cents: Mapped[int] = mapped_column(Integer, nullable=False)  # per unit, what staff agreed
    seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    market_cents: Mapped[int | None] = mapped_column(Integer)  # per unit, MXN, at pricing time
    suggested_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # per unit, from the offer math
    flagged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    excluded_reason: Mapped[str | None] = mapped_column(String)


class BuylistExclusion(Base):
    """Cards or whole games the store isn't buying: $0 offer with a reason."""
    __tablename__ = "buylist_exclusion"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    game_id: Mapped[str | None] = mapped_column(ForeignKey("game.id"))
    card_id: Mapped[str | None] = mapped_column(ForeignKey("card.id"))
    reason: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class BuylistQuote(Base):
    """E14: a list a customer sent from /vende. Valid for `buylist_quote_days`; staff open it at the counter as a
    trade-in draft. Offers are per unit, cash, at send time."""
    __tablename__ = "buylist_quote"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customer.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String, nullable=False, default="sent")  # sent | opened | accepted | cancelled | expired
    valid_until: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    cash_total_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    credit_total_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    trade_in_id: Mapped[int | None] = mapped_column(ForeignKey("trade_in.id"))
    note: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class BuylistQuoteItem(Base):
    __tablename__ = "buylist_quote_item"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    quote_id: Mapped[int] = mapped_column(ForeignKey("buylist_quote.id"), nullable=False, index=True)
    card_id: Mapped[str] = mapped_column(ForeignKey("card.id"), nullable=False)
    finish: Mapped[str] = mapped_column(String, nullable=False)
    condition: Mapped[str] = mapped_column(String, nullable=False)
    language: Mapped[str] = mapped_column(String, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    offer_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class BuylistWanted(Base):
    """E14 R4 «Buscamos»: a card or a whole set the store wants, with a bonus on the offer (online and at the counter)
    and an optional wanted quantity (caps how many one quote may bring)."""
    __tablename__ = "buylist_wanted"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    card_id: Mapped[str | None] = mapped_column(ForeignKey("card.id"))
    set_id: Mapped[str | None] = mapped_column(ForeignKey("card_set.id"))
    bonus_pct: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    full_market: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)   # «pagamos precio completo»
    wanted_qty: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
