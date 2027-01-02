"""Online orders on SKUs (E1 R12). Placing an order reserves the units;
cancelling releases them; pickup (POST /orders/{id}/pickup) charges the order as
a POS sale with `order_id`, which turns the reservation into a sale. The
customer gets an email when the order is ready and when it is cancelled."""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import email
from app.config import settings
from app.database import get_db
from app.models.account import StaffUser
from app.models.customer import Customer
from app.models.order import Order
from app.models.sku import OrderLine, Sku
from app.money import from_cents
from app.security.deps import Actor, actor, require_staff
from app.services import inventory, online_orders
from app.services import sales as sales_svc
from app.services.audit import log_action
from app.services.auth import require_customer
from app.payments import mercadopago as mp
from app.payments import service as pay_svc
from app.store_time import today as store_today

router = APIRouter(prefix="/api/v1/orders", tags=["orders"])  # staff
public_router = APIRouter(prefix="/api/v1/public/orders", tags=["orders"])  # the customer's own orders

OPEN = ("pending", "confirmed", "ready")
TRANSITIONS = {"pending": {"confirmed", "ready", "cancelled"}, "confirmed": {"ready", "cancelled"},
               "ready": {"picked_up", "cancelled"}, "picked_up": set(), "cancelled": set()}


class OrderItemCreate(BaseModel):
    sku_id: int
    quantity: int = Field(1, ge=1)


class OrderCreate(BaseModel):
    items: list[OrderItemCreate] = Field(min_length=1)
    pickup_date: str
    pickup_time: str | None = None
    notes: str | None = None
    pay_online: bool = False          # E19: pay now with Mercado Pago (Checkout Pro)


def _order_dict(o: Order, lines: list[OrderLine] | None = None) -> dict:
    out = {"id": o.id, "customer_id": o.customer_id, "status": o.status,
           "subtotal_cents": o.subtotal_cents, "total_cents": o.total_cents,
           "subtotal": float(from_cents(o.subtotal_cents)), "total": float(from_cents(o.total_cents)),
           "pickup_date": o.pickup_date, "pickup_time": o.pickup_time, "notes": o.notes,
           "payment_status": o.payment_status, "payment_method": o.payment_method, "sale_id": o.sale_id,
           "created_at": o.created_at.isoformat() if o.created_at else None}
    if lines is not None:
        out["items"] = [{"sku_id": l.sku_id, "item_name": l.description, "quantity": l.quantity,
                         "unit_price_cents": l.unit_price_cents, "unit_price": float(from_cents(l.unit_price_cents)),
                         "picked": l.picked} for l in lines]
    return out


@public_router.post("", status_code=201)
async def create_order(body: OrderCreate, customer: Customer = Depends(require_customer),
                       db: AsyncSession = Depends(get_db)):
    if body.pickup_date < (store_today() + timedelta(days=1)).isoformat():
        raise HTTPException(400, "Pickup date must be at least tomorrow")
    lines, subtotal = [], 0
    for item in body.items:
        sku = await db.get(Sku, item.sku_id)
        if sku is None or not sku.available_online or not sku.active or sku.shelf_price_cents is None:
            raise HTTPException(404, f"item {item.sku_id} is not available online")
        if item.quantity > sku.online_quantity:
            raise HTTPException(400, f"only {sku.online_quantity} of {sku.name} available online")
        lines.append((sku, item.quantity))
        subtotal += sku.shelf_price_cents * item.quantity
    if body.pay_online and not mp.configured():
        raise HTTPException(400, "El pago en línea no está disponible por ahora; aparta y paga al recoger.")
    order = Order(customer_id=customer.id, status="pending", subtotal_cents=subtotal, total_cents=subtotal,
                  pickup_date=body.pickup_date, pickup_time=body.pickup_time, notes=body.notes,
                  payment_method=pay_svc.ONLINE if body.pay_online else None)
    db.add(order)
    await db.flush()
    try:
        for sku, qty in lines:
            await inventory.reserve(db, sku.id, qty, ref_type="order", ref_id=order.id)
            sku.online_quantity -= qty
            db.add(OrderLine(order_id=order.id, sku_id=sku.id, description=sku.name, quantity=qty,
                             unit_price_cents=sku.shelf_price_cents))
    except inventory.InsufficientStock as exc:
        await db.rollback()
        raise HTTPException(409, str(exc))
    await db.commit()
    payment = await mp.start_payment(db, order, customer.email) if body.pay_online else None
    await db.commit()
    return await _public_order(db, order, payment)


async def _public_order(db: AsyncSession, order: Order, payment=None) -> dict:
    out = _order_dict(order, (await db.execute(select(OrderLine).where(OrderLine.order_id == order.id))).scalars().all())
    out["payment"] = pay_svc.view(payment or await pay_svc.latest(db, order.id))
    return out


async def _own_order(db: AsyncSession, order_id: int, customer: Customer) -> Order:
    order = await db.get(Order, order_id)
    if order is None or order.customer_id != customer.id:
        raise HTTPException(404, "Order not found")  # someone else's order looks like no order (R4)
    return order


@public_router.post("/{order_id}/pay")
async def pay_order(order_id: int, customer: Customer = Depends(require_customer), db: AsyncSession = Depends(get_db)):
    """E19: a new Mercado Pago checkout for an open, unpaid order (first try failed, or switching from pay at pickup)."""
    order = await _own_order(db, order_id, customer)
    if not mp.configured():
        raise HTTPException(400, "El pago en línea no está disponible por ahora.")
    if order.status not in OPEN or order.payment_status in ("paid", "refunded", "charged_back"):
        raise HTTPException(409, "Este pedido ya no se puede pagar en línea.")
    last = await pay_svc.latest(db, order.id)
    if last and last.status == "action_required" and last.status_detail in pay_svc.WAITING_OFFLINE:
        raise HTTPException(409, "Tienes un pago pendiente (OXXO o transferencia); complétalo o espera a que venza.")
    order.payment_method = pay_svc.ONLINE
    order.payment_status = "pending"          # a fresh attempt; the old decline no longer applies
    payment = await mp.start_payment(db, order, customer.email)
    await db.commit()
    return await _public_order(db, order, payment)


@public_router.post("/{order_id}/payment/refresh")
async def refresh_payment(order_id: int, customer: Customer = Depends(require_customer), db: AsyncSession = Depends(get_db)):
    """E19: the order page asks us to check with Mercado Pago (at most every 5 s per payment); the state still comes
    from MP's API, never from the browser."""
    order = await _own_order(db, order_id, customer)
    p = await pay_svc.latest(db, order.id)
    if p and p.status in pay_svc.OPEN and p.mp_order_id and (
            p.updated_at is None or datetime.utcnow() - p.updated_at > timedelta(seconds=5)):
        try:
            await pay_svc.refresh(db, p)
        except mp.MPError:
            p.updated_at = datetime.utcnow()     # back off; the job and the webhook will catch up
        await db.commit()
    return await _public_order(db, order)


def _customer(c: Customer | None) -> dict | None:
    return {"id": c.id, "name": c.name, "email": c.email, "phone": c.phone} if c else None


async def _staff_order(db: AsyncSession, o: Order, with_lines: bool = True) -> dict:
    lines = (await db.execute(select(OrderLine).where(OrderLine.order_id == o.id))).scalars().all()
    out = _order_dict(o, lines if with_lines else None)
    out["customer"] = _customer(await db.get(Customer, o.customer_id))
    out["item_count"] = sum(l.quantity for l in lines)
    if with_lines:
        for item, line in zip(out["items"], lines):
            sku = await db.get(Sku, line.sku_id)
            item["code"] = sku.code if sku else None
        from app.services import locations
        where = await locations.where(db, [l.sku_id for l in lines])
        for item, line in zip(out["items"], lines):
            item["locations"] = where.get(line.sku_id, [])   # pick list: where to find it
    return out


@router.get("")
async def list_orders(customer_id: int | None = None, status: str | None = None, q: str | None = None,
                      page: int = Query(1, ge=1), per_page: int = Query(50, ge=1, le=200),
                      db: AsyncSession = Depends(get_db)):
    """status: one status, or "open" for pending + confirmed + ready. q: order
    number or customer name/email."""
    query = select(Order)
    if customer_id:
        query = query.where(Order.customer_id == customer_id)
    if status == "open":
        query = query.where(Order.status.in_(OPEN))
    elif status:
        query = query.where(Order.status == status)
    if q and q.strip():
        term = q.strip().lstrip("#")
        match = Customer.name.ilike(f"%{term}%") | Customer.email.ilike(f"%{term}%")
        ids = select(Customer.id).where(match)
        query = query.where(Order.customer_id.in_(ids) | (Order.id == int(term) if term.isdigit() else False))
    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    order_by = (Order.pickup_date.asc(), Order.id.asc()) if status == "open" else (Order.id.desc(),)
    rows = (await db.execute(query.order_by(*order_by).offset((page - 1) * per_page).limit(per_page))).scalars().all()
    counts = dict((await db.execute(select(Order.status, func.count()).group_by(Order.status))).all())
    return {"items": [await _staff_order(db, o, with_lines=False) for o in rows], "total": total, "page": page,
            "counts": counts}


@public_router.get("")
async def my_orders(customer: Customer = Depends(require_customer), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(Order).where(Order.customer_id == customer.id).order_by(Order.id.desc()))).scalars()
    return [_order_dict(o) for o in rows]


@public_router.get("/{order_id}")
async def my_order(order_id: int, customer: Customer = Depends(require_customer), db: AsyncSession = Depends(get_db)):
    return await _public_order(db, await _own_order(db, order_id, customer))


@router.get("/{order_id}")
async def get_order(order_id: int, db: AsyncSession = Depends(get_db)):
    order = await db.get(Order, order_id)
    if order is None:
        raise HTTPException(404, "Order not found")
    return await _staff_order(db, order)


async def _notify(db: AsyncSession, order: Order, template: str, extra_ctx: dict | None = None) -> None:
    customer = await db.get(Customer, order.customer_id)
    if customer is None:
        return
    url = f"{settings.public_base_url.rstrip('/')}/mis-pedidos/{order.id}"
    extra = {"paid": order.payment_status == "paid"} if template == "order_ready" else dict(extra_ctx or {})
    await email.send(db, customer.email, template, customer.locale or "es", name=customer.name, url=url,
                     order_id=order.id, pickup_date=order.pickup_date, **extra)


@router.patch("/{order_id}/status")
async def update_order_status(order_id: int, status: str, db: AsyncSession = Depends(get_db),
                              who: Actor = Depends(actor)):
    order = await db.get(Order, order_id)
    if order is None:
        raise HTTPException(404, "Order not found")
    if status not in TRANSITIONS:
        raise HTTPException(400, f"Invalid status. Must be one of: {sorted(TRANSITIONS)}")
    if status not in TRANSITIONS[order.status]:
        raise HTTPException(409, f"can't go from {order.status} to {status}")
    if status == "picked_up":
        raise HTTPException(409, "pick up an order by completing a POS sale for it")
    if status == "cancelled" and order.payment_method == pay_svc.ONLINE and order.payment_status == "paid":
        raise HTTPException(409, "este pedido ya está pagado en línea; usa «Cancelar y reembolsar»")
    if status == "cancelled":
        await online_orders.release(db, order)
        if order.payment_method == pay_svc.ONLINE:
            await pay_svc.cancel_open(db, order.id)      # its Mercado Pago link can't be paid afterwards
    previous = order.status
    order.status = status
    order.updated_at = datetime.utcnow()
    await log_action(db, "order", order.id, "status", {"from": previous, "to": status}, actor=who)
    if status in ("ready", "cancelled"):
        await _notify(db, order, f"order_{status}")
    await db.commit()
    return await _staff_order(db, order)


class CancelPaidIn(BaseModel):
    refund_to: str = Field(..., pattern="^(mercadopago|store_credit)$")
    reason: str | None = None


@router.post("/{order_id}/cancel-paid")
async def cancel_paid(order_id: int, body: CancelPaidIn, db: AsyncSession = Depends(get_db),
                      staff: StaffUser = Depends(require_staff), who: Actor = Depends(actor)):
    # Owner only: refunds cost the store Mercado Pago fees; customers ask staff and the owner approves.
    """E19 task 5: cancel an order already paid online, refunding to the customer's card (Mercado Pago) or as store
    credit (the customer chooses)."""
    from app.services import ledger
    if staff.role != "owner":
        raise HTTPException(403, "solo el dueño puede cancelar y reembolsar un pedido pagado en línea")
    order = await db.get(Order, order_id)
    if order is None:
        raise HTTPException(404, "Order not found")
    if order.status not in OPEN or order.payment_method != pay_svc.ONLINE or order.payment_status != "paid":
        raise HTTPException(409, "solo se cancelan así pedidos abiertos pagados en línea")
    amount = order.total_cents
    if body.refund_to == "mercadopago":
        try:
            await pay_svc.refund(db, order.id, None, reason=body.reason or "pedido cancelado", staff_id=staff.id)
        except pay_svc.RefundError as exc:
            await db.rollback()
            raise HTTPException(409, str(exc))
    else:
        await ledger.post(db, order.customer_id, "credit", amount, "refund", ref_type="order", ref_id=order.id,
                          staff_id=staff.id, note=f"Pedido #{order.id} cancelado (pagado con Mercado Pago)")
        order.payment_status = "refunded"
    await online_orders.release(db, order)
    order.status, order.updated_at = "cancelled", datetime.utcnow()
    await log_action(db, "order", order.id, "status", {"from": "paid", "to": "cancelled", "refund_to": body.refund_to,
                                                        "amount_cents": amount, "reason": body.reason}, actor=who)
    await _notify(db, order, "order_cancelled", {"refund_cents": amount, "refund_to": body.refund_to})
    await db.commit()
    return await _staff_order(db, order)


class PaymentIn(BaseModel):
    method: str
    amount_cents: int = Field(..., gt=0)
    tendered_cents: int | None = Field(None, ge=0)
    reference: str | None = None


class PickupIn(BaseModel):
    payments: list[PaymentIn] = Field(default_factory=list)   # empty for an order already paid online
    expected_total_cents: int | None = None


@router.post("/{order_id}/pickup")
async def pickup(order_id: int, body: PickupIn, db: AsyncSession = Depends(get_db),
                 staff: StaffUser = Depends(require_staff), who: Actor = Depends(actor)):
    """Charge the order at the counter: one POS sale for all its lines at the
    price the customer reserved, taking the units out of the reservation."""
    order = await db.get(Order, order_id)
    if order is None:
        raise HTTPException(404, "Order not found")
    if order.status not in OPEN:
        raise HTTPException(409, f"el pedido está {order.status}; no se puede entregar")
    lines = (await db.execute(select(OrderLine).where(OrderLine.order_id == order_id).order_by(OrderLine.id))).scalars().all()
    paid_online = order.payment_method == pay_svc.ONLINE and order.payment_status == "paid"
    if paid_online:
        # E19 task 4: already paid with Mercado Pago. Nothing is charged at the counter; the sale records the MP payment.
        mp_pay = (await db.execute(select(pay_svc.Payment).where(pay_svc.Payment.order_id == order.id,
                                                                  pay_svc.Payment.status.in_(pay_svc.PAID))
                                   .order_by(pay_svc.Payment.id.desc()))).scalars().first()
        if mp_pay is None or mp_pay.amount_cents != order.total_cents:
            raise HTTPException(409, "el pago en línea no coincide con el total del pedido; revísalo con el dueño")
        payments = [sales_svc.PaymentRequest("mercadopago", order.total_cents, reference=mp_pay.mp_payment_id or mp_pay.mp_order_id)]
    else:
        if order.payment_status in ("refunded", "charged_back"):
            raise HTTPException(409, "el pago en línea de este pedido se reembolsó o tiene contracargo; avísale al dueño")
        if not body.payments:
            raise HTTPException(422, "agrega un pago")
        payments = [sales_svc.PaymentRequest(**p.model_dump()) for p in body.payments]
    try:
        sale = await sales_svc.complete_sale(
            db, [sales_svc.LineRequest(sku_id=l.sku_id, quantity=l.quantity, unit_shelf_cents=l.unit_price_cents) for l in lines],
            payments, expected_total_cents=body.expected_total_cents, notes=f"Pedido #{order.id}",
            staff_user_id=staff.id, customer_id=order.customer_id, order_id=order.id, online_paid=paid_online)
    except sales_svc.TotalMismatch as exc:
        await db.rollback()
        raise HTTPException(409, {"message": str(exc), "expected": exc.expected, "actual": exc.actual})
    except sales_svc.NoOpenShift as exc:
        await db.rollback()
        raise HTTPException(409, {"message": str(exc), "code": "no_open_shift"})
    except (sales_svc.SaleError, inventory.InventoryError) as exc:
        await db.rollback()
        raise HTTPException(422, str(exc))
    for l in lines:
        l.picked = True
    order.status, order.sale_id, order.payment_status = "picked_up", sale.id, "paid"
    if not paid_online:
        order.payment_method = body.payments[0].method if len(body.payments) == 1 else "mixed"
    order.updated_at = datetime.utcnow()
    await log_action(db, "order", order.id, "pickup", {"sale_id": sale.id}, actor=who)
    await db.commit()
    out = await _staff_order(db, order)
    out["sale"] = {"id": sale.id, "number": sale.number, "total_cents": sale.total_cents, "change_cents": sale.change_cents}
    return out
