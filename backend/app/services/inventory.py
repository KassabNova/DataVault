"""Inventory service (E1 R1.5, R1.6, R11.1): the only code that changes
sku.quantity or sku.reserved_quantity.

Every change is one conditional UPDATE (so two terminals can't sell the last
copy) plus one stock_movement row. Untracked SKUs (services, events,
made-to-order food) never change quantity and record no movement.

Invariants (checked by the database too): 0 <= reserved <= quantity, and
quantity equals the sum of its movements' deltas.
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.sku import StockMovement

RECEIPTS = {"receive", "trade_in", "import", "intake"}  # stock in at a cost: weighted average
ADJUST_REASONS = {"adjust_count", "adjust_damaged", "adjust_lost", "adjust_found", "adjust_personal"}
REASONS = ADJUST_REASONS | {"sale", "return", "void", "receive", "order_reserve", "order_release",
                            "order_pickup", "import", "intake", "audit", "trade_in"}


class InventoryError(ValueError):
    pass


class SkuNotFound(InventoryError):
    pass


class InsufficientStock(InventoryError):
    def __init__(self, sku_id: int, requested: int, available: int):
        super().__init__(f"SKU {sku_id}: requested {requested}, only {available} available")
        self.sku_id, self.requested, self.available = sku_id, requested, available


@dataclass(frozen=True)
class StockState:
    sku_id: int
    quantity: int
    reserved_quantity: int
    cost_cents: int | None
    tracked: bool

    @property
    def sellable(self) -> int:
        return self.quantity - self.reserved_quantity


async def state(db: AsyncSession, sku_id: int) -> StockState:
    row = (await db.execute(text(
        "SELECT id, quantity, reserved_quantity, cost_cents, tracked FROM sku WHERE id = :id"), {"id": sku_id})).first()
    if row is None:
        raise SkuNotFound(f"SKU {sku_id} not found")
    return StockState(row[0], row[1], row[2], row[3], bool(row[4]))


async def apply(db: AsyncSession, sku_id: int, delta: int, reason: str, *, reserved_delta: int = 0,
                ref_type: str | None = None, ref_id: str | int | None = None, unit_cost_cents: int | None = None,
                staff_user_id: int | None = None, note: str | None = None, location_id: int | None = None) -> StockState:
    """Change quantity by `delta` and reserved by `reserved_delta` atomically.
    Raises InsufficientStock when the result would break 0 <= reserved <= quantity.
    The caller owns the transaction (commit/rollback)."""
    if reason not in REASONS:
        raise InventoryError(f"unknown reason {reason}")
    if delta == 0 and reserved_delta == 0:
        raise InventoryError("nothing to change")
    before = await state(db, sku_id)
    if not before.tracked:
        if reason == "receive":
            raise InventoryError(f"SKU {sku_id} is untracked; it has no stock to receive")
        return before

    row = (await db.execute(text(
        """UPDATE sku SET quantity = quantity + :d, reserved_quantity = reserved_quantity + :r,
                          updated_at = CURRENT_TIMESTAMP
           WHERE id = :id AND quantity + :d >= 0 AND reserved_quantity + :r >= 0
                 AND reserved_quantity + :r <= quantity + :d
           RETURNING quantity, reserved_quantity"""),
        {"id": sku_id, "d": delta, "r": reserved_delta})).first()
    if row is None:
        now = await state(db, sku_id)
        requested = max(-delta, reserved_delta, -reserved_delta)
        available = now.reserved_quantity if reserved_delta < 0 else now.sellable
        raise InsufficientStock(sku_id, requested, available)
    quantity, reserved = row

    cost = before.cost_cents
    if reason in RECEIPTS and delta > 0 and unit_cost_cents is not None:
        old_qty = max(before.quantity, 0)
        cost = unit_cost_cents if cost is None or old_qty == 0 else \
            (old_qty * cost + delta * unit_cost_cents + (old_qty + delta) // 2) // (old_qty + delta)
        await db.execute(text("UPDATE sku SET cost_cents = :c WHERE id = :id"), {"c": cost, "id": sku_id})

    if delta:   # singles also live in drawers and stacks (E5): keep sum(location_stock) == quantity
        cat = (await db.execute(text("SELECT category_id FROM sku WHERE id = :id"), {"id": sku_id})).scalar()
        if cat == "single":
            from app.services import locations
            try:
                await locations.on_stock_change(db, sku_id, delta, location_id)
            except locations.LocationError as exc:
                raise InventoryError(str(exc)) from exc
    db.add(StockMovement(sku_id=sku_id, delta=delta, reserved_delta=reserved_delta, quantity_after=quantity,
                         reason=reason, ref_type=ref_type, ref_id=str(ref_id) if ref_id is not None else None,
                         unit_cost_cents=unit_cost_cents, staff_user_id=staff_user_id, note=note))
    await db.flush()
    return StockState(sku_id, quantity, reserved, cost, True)


# --- named operations ---------------------------------------------------------

async def receive(db, sku_id: int, qty: int, unit_cost_cents: int | None = None, **ref) -> StockState:
    if qty <= 0:
        raise InventoryError("receive quantity must be positive")
    return await apply(db, sku_id, qty, "receive", unit_cost_cents=unit_cost_cents, **ref)


async def sell(db, sku_id: int, qty: int, **ref) -> StockState:
    """Counter sale: only unreserved units can be sold."""
    if qty <= 0:
        raise InventoryError("sale quantity must be positive")
    return await apply(db, sku_id, -qty, "sale", **ref)


async def restock(db, sku_id: int, qty: int, reason: str = "return", **ref) -> StockState:
    if reason not in ("return", "void"):
        raise InventoryError("restock reason must be return or void")
    return await apply(db, sku_id, qty, reason, **ref)


async def reserve(db, sku_id: int, qty: int, **ref) -> StockState:
    return await apply(db, sku_id, 0, "order_reserve", reserved_delta=qty, **ref)


async def release(db, sku_id: int, qty: int, **ref) -> StockState:
    return await apply(db, sku_id, 0, "order_release", reserved_delta=-qty, **ref)


async def pickup(db, sku_id: int, qty: int, **ref) -> StockState:
    """A reserved online-order unit leaves the store."""
    return await apply(db, sku_id, -qty, "order_pickup", reserved_delta=-qty, **ref)


async def adjust(db, sku_id: int, delta: int, reason: str, note: str | None = None, **ref) -> StockState:
    if reason not in ADJUST_REASONS:
        raise InventoryError(f"adjust reason must be one of {sorted(ADJUST_REASONS)}")
    return await apply(db, sku_id, delta, reason, note=note, **ref)


async def set_counted(db, sku_id: int, counted: int, **ref) -> StockState | None:
    """Stock count: set quantity to `counted` (no-op when equal)."""
    now = await state(db, sku_id)
    if counted == now.quantity or not now.tracked:
        return None
    return await apply(db, sku_id, counted - now.quantity, "adjust_count", **ref)
