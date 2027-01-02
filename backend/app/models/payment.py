from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Payment(Base):
    """One online payment attempt for an order (E19). Status fields hold Mercado Pago's own values; `raw` is the
    last order JSON MP returned (source of truth is always a GET to MP, never the browser)."""

    __tablename__ = "payment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("order.id"), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String, nullable=False, default="mercadopago")
    idempotency_key: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    method: Mapped[str] = mapped_column(String, nullable=False)   # checkout_pro; then MP payment type once paid
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    mp_order_id: Mapped[str | None] = mapped_column(String, unique=True)
    mp_payment_id: Mapped[str | None] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, nullable=False, default="new")   # new, then MP's order status
    status_detail: Mapped[str | None] = mapped_column(String)
    fee_cents: Mapped[int | None] = mapped_column(Integer)
    refunded_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    checkout_url: Mapped[str | None] = mapped_column(String)
    ticket_url: Mapped[str | None] = mapped_column(String)
    reference: Mapped[str | None] = mapped_column(String)       # OXXO reference / barcode, SPEI reference
    error: Mapped[str | None] = mapped_column(String)
    live_mode: Mapped[bool | None] = mapped_column(Boolean)
    raw: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class PaymentEvent(Base):
    """A webhook as received from Mercado Pago (kept even when the signature fails)."""

    __tablename__ = "payment_event"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    received_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    provider: Mapped[str] = mapped_column(String, nullable=False, default="mercadopago")
    topic: Mapped[str | None] = mapped_column(String)
    action: Mapped[str | None] = mapped_column(String)
    data_id: Mapped[str | None] = mapped_column(String)
    request_id: Mapped[str | None] = mapped_column(String)
    signature_ok: Mapped[bool] = mapped_column(Boolean, nullable=False)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime)
    result: Mapped[str | None] = mapped_column(String)
    body: Mapped[str | None] = mapped_column(String)
