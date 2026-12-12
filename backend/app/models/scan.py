from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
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
    __tablename__ = "trade_in"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customer.id"))
    payout_method: Mapped[str] = mapped_column(String, nullable=False)  # cash | credit
    total_payout_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    staff_user_id: Mapped[int | None] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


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
    offered_price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
