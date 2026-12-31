from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Customer(Base):
    __tablename__ = "customer"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    phone: Mapped[str | None] = mapped_column(String)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    locale: Mapped[str] = mapped_column(String, nullable=False, default="es")
    marketing_opt_in: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    # E2: profile, balances (cached; app.services.ledger is the only writer), activity
    code: Mapped[str | None] = mapped_column(String, unique=True)
    birthday_month: Mapped[int | None] = mapped_column(Integer)
    birthday_day: Mapped[int | None] = mapped_column(Integer)
    privacy_accepted_at: Mapped[datetime | None] = mapped_column(DateTime)
    terms_version_accepted: Mapped[str | None] = mapped_column(String)
    notes: Mapped[str | None] = mapped_column(String)
    credit_balance_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    points_balance_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_activity_at: Mapped[datetime | None] = mapped_column(DateTime)
    reengagement_step: Mapped[int | None] = mapped_column(Integer)
    reengagement_since: Mapped[datetime | None] = mapped_column(DateTime)
    last_birthday_award_year: Mapped[int | None] = mapped_column(Integer)
    anonymized_at: Mapped[datetime | None] = mapped_column(DateTime)


class LedgerEntry(Base):
    """One change to a customer's store credit or points (E2 R3). Never edited."""
    __tablename__ = "ledger_entry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customer.id"), nullable=False)
    account: Mapped[str] = mapped_column(String, nullable=False)
    delta_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    balance_after_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String, nullable=False)
    ref_type: Mapped[str | None] = mapped_column(String)
    ref_id: Mapped[int | None] = mapped_column(Integer)
    reverses_entry_id: Mapped[int | None] = mapped_column(ForeignKey("ledger_entry.id"))
    staff_user_id: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class MarketingSend(Base):
    __tablename__ = "marketing_send"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customer.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String, nullable=False)
    step_days: Mapped[int] = mapped_column(Integer, nullable=False)
    activity_since: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    outbox_id: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class StockAlert(Base):
    """E11 R6: «Avísame cuando llegue». One printing and finish (`card_id` + `finish`), or any printing of the
    card (`finish` NULL, matched by `print_group`). `seen` holds the matching variants in stock at the last check
    (JSON list of "card_id|finish"), so only a variant going from 0 to >0 triggers the email."""
    __tablename__ = "stock_alert"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customer.id"), nullable=False, index=True)
    card_id: Mapped[str] = mapped_column(ForeignKey("card.id"), nullable=False)
    finish: Mapped[str | None] = mapped_column(String)
    print_group: Mapped[str | None] = mapped_column(String)
    game_id: Mapped[str] = mapped_column(String, nullable=False)
    max_price_cents: Mapped[int | None] = mapped_column(Integer)
    seen: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    notified_at: Mapped[datetime | None] = mapped_column(DateTime)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime)

    __table_args__ = (Index("ix_stock_alert_open", "notified_at", "removed_at"),)


class VisitPlan(Base):
    """E12 «Voy a ir»: a customer says they'll come to play on a day and part of the day. Shown as counts only."""
    __tablename__ = "visit_plan"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customer.id"), nullable=False)
    day: Mapped[str] = mapped_column(String, nullable=False)          # YYYY-MM-DD, store time
    period: Mapped[str] = mapped_column(String, nullable=False)       # manana | tarde | noche
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    __table_args__ = (UniqueConstraint("customer_id", "day", "period"), Index("ix_visit_plan_day", "day"))
