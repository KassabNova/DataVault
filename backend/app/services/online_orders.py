"""Shared order actions used by the staff router and by online payments (E19)."""
from sqlalchemy import select

from app.models.order import Order
from app.models.sku import OrderLine, Sku
from app.services import inventory


async def release(db, order: Order) -> None:
    """Give the order's reserved units back to stock and to the online count (cancelling)."""
    for line in (await db.execute(select(OrderLine).where(OrderLine.order_id == order.id))).scalars():
        await inventory.release(db, line.sku_id, line.quantity, ref_type="order", ref_id=order.id)
        sku = await db.get(Sku, line.sku_id)
        sku.online_quantity += line.quantity
