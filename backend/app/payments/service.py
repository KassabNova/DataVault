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
        await alert_owners(db, order, "pagaron un pedido que ya estaba cancelado; reembólsalo")
    if new == "charged_back":
        await alert_owners(db, order, "el cliente desconoció el cargo (contracargo); revísalo en Mercado Pago")
    return True


async def refresh(db, p: Payment, client: mp.Client | None = None) -> bool:
    """GET the MP order behind `p` and sync it. Payments without an MP order id are left alone."""
    if not p.mp_order_id:
        return False
    data = await (client or mp.Client()).get_order(p.mp_order_id)
    changed = await sync(db, p, data)
    if changed and p.status in PAID:
        await _email_paid(db, p)
    if p.status in PAID and p.fee_cents is None:
        await fetch_fee(db, p, client)
    return changed


async def fetch_fee(db, p: Payment, client: mp.Client | None = None) -> int | None:
    """What Mercado Pago kept from this payment (fees paid by us, the collector), from GET /v1/payments/{number}.
    Errors leave it empty; the reconcile job tries again."""
    import json
    try:
        number = mp.summary(json.loads(p.raw or "{}")).get("payment_number")
        if not number:
            return None
        pay = await (client or mp.Client()).get_payment(number)
    except (mp.MPError, ValueError):
        return None
    fees = [f for f in pay.get("fee_details") or [] if f.get("fee_payer", "collector") == "collector"]
    p.fee_cents = round(sum(float(f.get("amount") or 0) for f in fees) * 100)
    return p.fee_cents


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
    for p in (await db.execute(select(Payment).where(Payment.status.in_(PAID + ("refunded",)), Payment.fee_cents.is_(None),
                                                     Payment.mp_order_id.is_not(None)))).scalars().all():
        if await fetch_fee(db, p, c) is not None:
            out["fees"] = out.get("fees", 0) + 1
    orders = (await db.execute(select(Order).where(Order.payment_method == ONLINE, Order.status.in_(("pending", "confirmed")),
                                                   Order.payment_status.not_in(("paid", "refunded", "charged_back"))))).scalars().all()
    for order in orders:
        p = await latest(db, order.id)
        if p is None or p.expires_at is None or p.expires_at > now or p.status in PAID:
            continue
        order.status, order.updated_at = "cancelled", now
        await online_orders.release(db, order)
        await cancel_open(db, order.id, c)
        await log_action(db, "order", order.id, "status", {"from": "pending", "to": "cancelled", "reason": "payment_expired"},
                         user="mercadopago")
        from app.routers.orders import _notify
        await _notify(db, order, "order_cancelled")
        out["expired"] += 1
    return out


# --- refunds and cancellations (task 5) ------------------------------------------------------------------------------

REFUND_DAYS = 180


class RefundError(ValueError):
    pass


async def paid_payment(db, order_id: int) -> Payment | None:
    return (await db.execute(select(Payment).where(Payment.order_id == order_id, Payment.status.in_(PAID + ("refunded",)))
                             .order_by(Payment.id.desc()))).scalars().first()


async def refund(db, order_id: int, amount_cents: int | None, *, reason: str, staff_id: int | None = None,
                 client: mp.Client | None = None) -> Payment:
    """Refund through Mercado Pago: the whole payment (`amount_cents=None`) or part of it. Caller commits.
    Raises RefundError (nothing changed in MP) when it can't be done."""
    import uuid
    p = await paid_payment(db, order_id)
    if p is None or not p.mp_order_id:
        raise RefundError("este pedido no tiene un pago de Mercado Pago aprobado")
    left = p.amount_cents - (p.refunded_cents or 0)
    amount = left if amount_cents is None else amount_cents
    if amount <= 0 or amount > left:
        raise RefundError(f"se pueden reembolsar hasta ${left / 100:,.2f}")
    if p.created_at and datetime.utcnow() - p.created_at > timedelta(days=REFUND_DAYS):
        raise RefundError("Mercado Pago solo reembolsa hasta 180 días después del pago; da crédito de tienda")
    full = amount == p.amount_cents and not p.refunded_cents
    try:
        data = await (client or mp.Client()).refund(p.mp_order_id, str(uuid.uuid4()), None if full else amount, p.mp_payment_id)
    except mp.MPError as e:
        raise RefundError(f"Mercado Pago no aceptó el reembolso ({e.status}): {str(e.body)[:200]}") from e
    p.refunded_cents = (p.refunded_cents or 0) + amount
    # the answer lists only the refunds; keep the order JSON (it has the payment number the fee lookup needs)
    refund_ids = [r.get("id") for r in ((data or {}).get("transactions") or {}).get("refunds") or []] if isinstance(data, dict) else []
    if p.refunded_cents >= p.amount_cents:
        p.status = "refunded"
    order = await db.get(Order, order_id)
    if order is not None and p.refunded_cents >= p.amount_cents:
        order.payment_status = "refunded"
    await log_action(db, "order", order_id, "refund", {"amount_cents": amount, "total_refunded_cents": p.refunded_cents,
                                                        "mp_order_id": p.mp_order_id, "refund_ids": refund_ids, "reason": reason},
                     user="mercadopago" if staff_id is None else "staff")
    return p


async def cancel_open(db, order_id: int, client: mp.Client | None = None) -> int:
    """Cancel the open (unpaid) Mercado Pago orders of one of our orders so they can't be paid afterwards. Errors are
    logged, not raised: MP also expires them on its own. Caller commits."""
    import uuid
    n = 0
    rows = (await db.execute(select(Payment).where(Payment.order_id == order_id, Payment.status.in_(OPEN),
                                                   Payment.mp_order_id.is_not(None)))).scalars().all()
    for p in rows:
        try:
            data = await (client or mp.Client()).cancel(p.mp_order_id, str(uuid.uuid4()))
            if isinstance(data, dict) and data.get("id"):
                mp.apply(p, data)
            p.status = p.status if p.status not in OPEN else "canceled"
            n += 1
        except mp.MPError as e:
            p.error = f"cancel: HTTP {e.status}"
    return n


async def alert_owners(db, order: Order, what: str) -> None:
    """Email the owners about a chargeback (or another payment problem that needs a person)."""
    from app import email
    from app.config import settings
    from app.models.account import StaffUser
    owners = (await db.execute(select(StaffUser).where(StaffUser.role == "owner"))).scalars().all()
    for o in owners:
        await email.send(db, o.email, "payment_alert", o.locale or "es", name=o.name, what=what, order_id=order.id,
                         url=f"{settings.public_base_url.rstrip('/')}/tienda/pedidos")
