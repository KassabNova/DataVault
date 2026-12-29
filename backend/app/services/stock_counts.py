"""Stock counts (E6 R4). Caller commits.

A count has a scope (category, game, card set, or all) and one line per SKU
counted. `expected_qty` is the system quantity at the moment the line is
counted, so the difference is `counted − expected`. Closing applies that
difference to the live quantity: a sale made after the line was counted (the
card already left the shelf the staff counted) doesn't become a false loss.
Counting a line again re-captures the expected quantity.
"""
from __future__ import annotations

import json
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card import Card
from app.models.ops import StockCount, StockCountLine
from app.models.sku import Sku
from app.services import inventory
from app.services.skus import lookup


class CountError(ValueError):
    pass


def scope_query(scope: dict):
    q = select(Sku).where(Sku.tracked.is_(True), Sku.active.is_(True))
    if scope.get("category"):
        q = q.where(Sku.category_id == scope["category"])
    if scope.get("game"):
        q = q.where(Sku.game_id == scope["game"])
    if scope.get("set_id"):
        q = q.where(Sku.card_id.in_(select(Card.id).where(Card.set_id == scope["set_id"])))
    return q


def in_scope(sku: Sku, scope: dict, card_set: str | None) -> bool:
    return (sku.tracked and (not scope.get("category") or sku.category_id == scope["category"])
            and (not scope.get("game") or sku.game_id == scope["game"])
            and (not scope.get("set_id") or card_set == scope["set_id"]))


async def start(db: AsyncSession, name: str, scope: dict, staff_id: int | None) -> StockCount:
    scope = {k: v for k, v in scope.items() if k in ("category", "game", "set_id") and v}
    c = StockCount(name=name.strip() or "Conteo", scope=json.dumps(scope), status="open", started_by=staff_id,
                   started_at=datetime.utcnow())
    db.add(c)
    await db.flush()
    return c


def _open(c: StockCount) -> None:
    if c.status != "open":
        raise CountError(f"el conteo #{c.id} ya está {'cerrado' if c.status == 'closed' else 'cancelado'}")


async def record(db: AsyncSession, c: StockCount, staff_id: int | None, *, sku_id: int | None = None,
                 code: str | None = None, counted: int | None = None, add: int | None = None) -> StockCountLine:
    """Set (`counted`) or add to (`add`, e.g. one scan) the counted quantity of a SKU."""
    _open(c)
    sku = await db.get(Sku, sku_id) if sku_id else (await lookup(db, code) if code else None)
    if sku is None:
        raise CountError(f"no encontramos {code or sku_id}")
    card_set = (await db.get(Card, sku.card_id)).set_id if sku.card_id else None
    if not in_scope(sku, json.loads(c.scope), card_set):
        raise CountError(f"{sku.name} no es parte de este conteo")
    line = (await db.execute(select(StockCountLine).where(StockCountLine.count_id == c.id,
                                                          StockCountLine.sku_id == sku.id))).scalar_one_or_none()
    value = counted if counted is not None else (line.counted_qty if line else 0) + (add or 1)
    if value < 0:
        raise CountError("la cantidad contada no puede ser negativa")
    if line is None:
        line = StockCountLine(count_id=c.id, sku_id=sku.id, expected_qty=sku.quantity, counted_qty=value)
        db.add(line)
    else:
        line.counted_qty = value
        if counted is not None:  # a fresh full count of this SKU: compare against the system now
            line.expected_qty = sku.quantity
    line.counted_by, line.counted_at = staff_id, datetime.utcnow()
    await db.flush()
    return line


async def remove_line(db: AsyncSession, c: StockCount, sku_id: int) -> None:
    _open(c)
    line = (await db.execute(select(StockCountLine).where(StockCountLine.count_id == c.id,
                                                          StockCountLine.sku_id == sku_id))).scalar_one_or_none()
    if line:
        await db.delete(line)
        await db.flush()


async def uncounted(db: AsyncSession, c: StockCount, limit: int = 500) -> list[Sku]:
    counted = select(StockCountLine.sku_id).where(StockCountLine.count_id == c.id)
    q = scope_query(json.loads(c.scope)).where(Sku.quantity > 0, Sku.id.not_in(counted)).order_by(Sku.name).limit(limit)
    return (await db.execute(q)).scalars().all()


async def close(db: AsyncSession, c: StockCount, staff_id: int | None, zero_uncounted: bool = False) -> dict:
    _open(c)
    lines = (await db.execute(select(StockCountLine).where(StockCountLine.count_id == c.id))).scalars().all()
    if zero_uncounted:
        for sku in await uncounted(db, c, limit=100000):
            line = StockCountLine(count_id=c.id, sku_id=sku.id, expected_qty=sku.quantity, counted_qty=0,
                                  counted_by=staff_id, counted_at=datetime.utcnow())
            db.add(line)
            lines.append(line)
    up = down = units_up = units_down = 0
    for line in lines:
        delta = line.counted_qty - line.expected_qty
        line.applied_delta = delta
        if delta == 0:
            continue
        try:
            await inventory.adjust(db, line.sku_id, delta, "adjust_count", note=f"Conteo #{c.id}",
                                   ref_type="stock_count", ref_id=c.id, staff_user_id=staff_id)
        except inventory.InventoryError as exc:
            sku = await db.get(Sku, line.sku_id)
            raise CountError(f"{sku.name}: {exc}") from exc
        if delta > 0:
            up, units_up = up + 1, units_up + delta
        else:
            down, units_down = down + 1, units_down - delta
    summary = {"lines": len(lines), "matched": len(lines) - up - down, "over": up, "short": down,
               "units_over": units_up, "units_short": units_down, "zeroed_uncounted": zero_uncounted}
    c.status, c.closed_by, c.closed_at, c.summary = "closed", staff_id, datetime.utcnow(), json.dumps(summary)
    await db.flush()
    return summary


async def cancel(db: AsyncSession, c: StockCount, staff_id: int | None) -> None:
    _open(c)
    c.status, c.closed_by, c.closed_at = "cancelled", staff_id, datetime.utcnow()
    await db.flush()
