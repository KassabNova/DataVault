"""E19: keep our orders in step with Mercado Pago.

The only inputs that change an order's payment state are Mercado Pago's own answers to GET /v1/orders/{id}: after a
verified webhook, when the customer's order page asks for a refresh, and from the `mp_reconcile` job. The browser's
return from the checkout is never trusted.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select

import app.models.sale  # noqa: F401  (Order.sale_id's table must be mapped when a job runs outside the web app)
from app.models.order import Order
from app.models.payment import Payment
from app.payments import mercadopago as mp
from app.services.audit import log_action

OPEN = ("new", "created", "processing", "action_required")
PAID = ("processed",)
# MP order status -> our order.payment_status
ORDER_PAYMENT = {"processed": "paid", "action_required": "awaiting", "processing": "processing", "created": "pending",
                 "failed": "failed", "canceled": "failed", "expired": "failed", "refunded": "refunded",
                 "charged_back": "charged_back"}
WAITING_OFFLINE = ("waiting_payment", "waiting_transfer")    # OXXO / cash / SPEI slip issued, not paid yet
ONLINE = "mercadopago"


def decline_reason(p: Payment) -> str | None:
    """The last attempt's status_detail when it failed (e.g. rejected_by_issuer), from the stored MP order."""
    import json
    try:
        s = mp.summary(json.loads(p.raw)) if p.raw else {}
    except ValueError:
        return None
    return s.get("payment_status_detail") if s.get("payment_status") in ("failed", "rejected") else None


def view(p: Payment | None) -> dict | None:
    if p is None:
        return None
    return {"id": p.id, "status": p.status, "status_detail": p.status_detail, "method": p.method, "decline": decline_reason(p),
            "checkout_url": p.checkout_url if p.status in OPEN else None, "ticket_url": p.ticket_url,
            "reference": p.reference, "error": bool(p.error), "amount_cents": p.amount_cents,
            "expires_at": p.expires_at.isoformat() + "Z" if p.expires_at else None,
            "updated_at": p.updated_at.isoformat() + "Z" if p.updated_at else None}


async def latest(db, order_id: int) -> Payment | None:
    return (await db.execute(select(Payment).where(Payment.order_id == order_id).order_by(Payment.id.desc()).limit(1))).scalars().first()


async def sync(db, p: Payment, data: dict) -> bool:
    """Apply an MP order to our payment row and its order. Returns True when the order's payment state changed."""
    mp.apply(p, data)
    p.updated_at = datetime.utcnow()
    order = await db.get(Order, p.order_id)
    if order is None:
        return False
    new = ORDER_PAYMENT.get(p.status)
    if p.status == "action_required" and p.status_detail not in WAITING_OFFLINE:
        new = "failed"           # waiting_retry: the card was declined; MP's page lets them try again
    if new is None or order.payment_status == new:
        return False
    if order.payment_status == "paid" and new in ("failed", "pending", "processing", "awaiting"):
        # a later failed retry never un-pays an order that another payment already paid
        other = (await db.execute(select(Payment.id).where(Payment.order_id == order.id, Payment.status.in_(PAID),
                                                           Payment.id != p.id))).first()
        if other:
            return False
    previous = order.payment_status
    order.payment_status = new
    if new == "paid":
        order.payment_method = ONLINE
    order.updated_at = datetime.utcnow()
    await log_action(db, "order", order.id, "payment", {"from": previous, "to": new, "mp_order_id": p.mp_order_id,
                                                        "mp_payment_id": p.mp_payment_id, "detail": p.status_detail},
                     user="mercadopago")
    if new == "paid" and order.status == "cancelled":
        await log_action(db, "order", order.id, "paid_after_cancel", {"mp_order_id": p.mp_order_id}, user="mercadopago")
    return True


async def refresh(db, p: Payment, client: mp.Client | None = None) -> bool:
    """GET the MP order behind `p` and sync it. Payments without an MP order id are left alone."""
    if not p.mp_order_id:
        return False
    data = await (client or mp.Client()).get_order(p.mp_order_id)
    changed = await sync(db, p, data)
    if changed and p.status in PAID:
        await _email_paid(db, p)
    return changed


async def _email_paid(db, p: Payment) -> None:
    from app import email
    from app.config import settings
    from app.models.customer import Customer
    order = await db.get(Order, p.order_id)
    customer = await db.get(Customer, order.customer_id) if order else None
    if customer is None:
        return
    await email.send(db, customer.email, "order_paid", customer.locale or "es", name=customer.name,
                     url=f"{settings.public_base_url.rstrip('/')}/mis-pedidos/{order.id}", order_id=order.id,
                     pickup_date=order.pickup_date)


async def reconcile(db, client: mp.Client | None = None, now: datetime | None = None, min_age_s: int = 120) -> dict:
    """Catch missed webhooks (GET every open payment older than `min_age_s`) and cancel online orders whose payment
    window passed unpaid. Caller commits."""
    from app.services import online_orders
    now = now or datetime.utcnow()
    c = client or mp.Client()
    out = {"checked": 0, "changed": 0, "expired": 0, "errors": 0}
    rows = (await db.execute(select(Payment).where(Payment.status.in_(OPEN), Payment.mp_order_id.is_not(None),
                                                   Payment.created_at < now - timedelta(seconds=min_age_s)))).scalars().all()
    for p in rows:
        out["checked"] += 1
        try:
            out["changed"] += await refresh(db, p, c)
        except mp.MPError:
            out["errors"] += 1
    orders = (await db.execute(select(Order).where(Order.payment_method == ONLINE, Order.status.in_(("pending", "confirmed")),
                                                   Order.payment_status.not_in(("paid", "refunded", "charged_back"))))).scalars().all()
    for order in orders:
        p = await latest(db, order.id)
        if p is None or p.expires_at is None or p.expires_at > now or p.status in PAID:
            continue
        order.status, order.updated_at = "cancelled", now
        await online_orders.release(db, order)
        await log_action(db, "order", order.id, "status", {"from": "pending", "to": "cancelled", "reason": "payment_expired"},
                         user="mercadopago")
        from app.routers.orders import _notify
        await _notify(db, order, "order_cancelled")
        out["expired"] += 1
    return out
