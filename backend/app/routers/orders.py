"""Online orders on SKUs (E1 R12). Placing an order reserves the units;
cancelling releases them; pickup is a POS sale with `order_id` (task 10 adds
the staff page; for now PATCH status=picked_up records the pickup sale)."""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.customer import Customer
from app.models.order import Order
from app.models.sku import OrderLine, Sku
from app.money import from_cents
from app.services import inventory
from app.services.auth import require_customer

router = APIRouter(prefix="/api/v1/orders", tags=["orders"])  # staff
public_router = APIRouter(prefix="/api/v1/public/orders", tags=["orders"])  # the customer's own orders

TRANSITIONS = {"pending": {"confirmed", "cancelled"}, "confirmed": {"ready", "cancelled"},
               "ready": {"picked_up", "cancelled"}, "picked_up": set(), "cancelled": set()}


class OrderItemCreate(BaseModel):
    sku_id: int | None = None
    # Older shop clients send the id in one of these; both are SKU ids now.
    inventory_item_id: int | None = None
    product_id: int | None = None
    quantity: int = Field(1, ge=1)

    @property
    def resolved_id(self) -> int | None:
        return self.sku_id or self.inventory_item_id or self.product_id


class OrderCreate(BaseModel):
    items: list[OrderItemCreate] = Field(min_length=1)
    pickup_date: str
    pickup_time: str | None = None
    notes: str | None = None


def _order_dict(o: Order, lines: list[OrderLine] | None = None) -> dict:
    out = {"id": o.id, "customer_id": o.customer_id, "status": o.status,
           "subtotal_cents": o.subtotal_cents, "total_cents": o.total_cents,
           "subtotal": float(from_cents(o.subtotal_cents)), "total": float(from_cents(o.total_cents)),
           "pickup_date": o.pickup_date, "pickup_time": o.pickup_time, "notes": o.notes,
           "payment_status": o.payment_status, "sale_id": o.sale_id,
           "created_at": o.created_at.isoformat() if o.created_at else None}
    if lines is not None:
        out["items"] = [{"sku_id": l.sku_id, "item_name": l.description, "quantity": l.quantity,
                         "unit_price_cents": l.unit_price_cents, "unit_price": float(from_cents(l.unit_price_cents)),
                         "picked": l.picked} for l in lines]
    return out


@public_router.post("", status_code=201)
async def create_order(body: OrderCreate, customer: Customer = Depends(require_customer),
                       db: AsyncSession = Depends(get_db)):
    if body.pickup_date < (date.today() + timedelta(days=1)).isoformat():
        raise HTTPException(400, "Pickup date must be at least tomorrow")
    lines, subtotal = [], 0
    for item in body.items:
        sku = await db.get(Sku, item.resolved_id) if item.resolved_id else None
        if sku is None or not sku.available_online or not sku.active or sku.shelf_price_cents is None:
            raise HTTPException(404, f"item {item.resolved_id} is not available online")
        if item.quantity > sku.online_quantity:
            raise HTTPException(400, f"only {sku.online_quantity} of {sku.name} available online")
        lines.append((sku, item.quantity))
        subtotal += sku.shelf_price_cents * item.quantity
    order = Order(customer_id=customer.id, status="pending", subtotal_cents=subtotal, total_cents=subtotal,
                  pickup_date=body.pickup_date, pickup_time=body.pickup_time, notes=body.notes)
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
    return _order_dict(order, (await db.execute(select(OrderLine).where(OrderLine.order_id == order.id))).scalars().all())


@router.get("")
async def list_orders(customer_id: int | None = None, status: str | None = None, page: int = Query(1, ge=1),
                      per_page: int = Query(50, ge=1, le=200), db: AsyncSession = Depends(get_db)):
    q = select(Order)
    if customer_id:
        q = q.where(Order.customer_id == customer_id)
    if status:
        q = q.where(Order.status == status)
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = (await db.execute(q.order_by(Order.id.desc()).offset((page - 1) * per_page).limit(per_page))).scalars()
    return {"items": [_order_dict(o) for o in rows], "total": total, "page": page}


@public_router.get("")
async def my_orders(customer: Customer = Depends(require_customer), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(Order).where(Order.customer_id == customer.id).order_by(Order.id.desc()))).scalars()
    return [_order_dict(o) for o in rows]


@public_router.get("/{order_id}")
async def my_order(order_id: int, customer: Customer = Depends(require_customer), db: AsyncSession = Depends(get_db)):
    order = await db.get(Order, order_id)
    if order is None or order.customer_id != customer.id:
        raise HTTPException(404, "Order not found")  # someone else's order looks like no order (R4)
    lines = (await db.execute(select(OrderLine).where(OrderLine.order_id == order_id))).scalars().all()
    return _order_dict(order, lines)


@router.get("/{order_id}")
async def get_order(order_id: int, db: AsyncSession = Depends(get_db)):
    order = await db.get(Order, order_id)
    if order is None:
        raise HTTPException(404, "Order not found")
    lines = (await db.execute(select(OrderLine).where(OrderLine.order_id == order_id))).scalars().all()
    return _order_dict(order, lines)


@router.patch("/{order_id}/status")
async def update_order_status(order_id: int, status: str, db: AsyncSession = Depends(get_db)):
    order = await db.get(Order, order_id)
    if order is None:
        raise HTTPException(404, "Order not found")
    if status not in TRANSITIONS:
        raise HTTPException(400, f"Invalid status. Must be one of: {sorted(TRANSITIONS)}")
    if status not in TRANSITIONS[order.status]:
        raise HTTPException(409, f"can't go from {order.status} to {status}")
    if status == "picked_up":
        raise HTTPException(409, "pick up an order by completing a POS sale for it")
    if status == "cancelled":
        for line in (await db.execute(select(OrderLine).where(OrderLine.order_id == order_id))).scalars():
            await inventory.release(db, line.sku_id, line.quantity, ref_type="order", ref_id=order_id)
            sku = await db.get(Sku, line.sku_id)
            sku.online_quantity += line.quantity
    order.status = status
    order.updated_at = datetime.utcnow()
    await db.commit()
    return {"id": order.id, "status": order.status}
