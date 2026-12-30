"""Drawers, stacks and binders (E5 task 8). Only singles are located; everything else stays location-less."""
from __future__ import annotations

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.location import Location, LocationStock

HOLDING = "SIN"


class LocationError(ValueError):
    pass


async def holding(db: AsyncSession) -> Location:
    loc = (await db.execute(select(Location).where(Location.code == HOLDING))).scalar_one_or_none()
    if loc is None:
        loc = Location(kind="holding", code=HOLDING, label="Sin ubicar")
        db.add(loc)
        await db.flush()
    return loc


async def _add(db, location_id: int, sku_id: int, qty: int) -> None:
    row = await db.get(LocationStock, (location_id, sku_id))
    if row is None:
        if qty < 0:
            raise LocationError("no hay piezas en esa ubicación")
        db.add(LocationStock(location_id=location_id, sku_id=sku_id, qty=qty))
    else:
        if row.qty + qty < 0:
            raise LocationError(f"esa ubicación solo tiene {row.qty}")
        row.qty += qty
        if row.qty == 0:
            await db.delete(row)
    await db.flush()


async def on_stock_change(db: AsyncSession, sku_id: int, delta: int, location_id: int | None = None) -> None:
    """Called by inventory.apply for tracked singles. In: to `location_id` or 'Sin ubicar'.
    Out: from `location_id` first, then 'Sin ubicar', then the fullest locations."""
    if delta == 0:
        return
    if delta > 0:
        await _add(db, location_id or (await holding(db)).id, sku_id, delta)
        return
    need = -delta
    rows = (await db.execute(select(LocationStock).where(LocationStock.sku_id == sku_id))).scalars().all()
    hold = (await holding(db)).id
    rows.sort(key=lambda r: (r.location_id != location_id, r.location_id != hold, -r.qty))
    for r in rows:
        take = min(need, r.qty)
        if take:
            await _add(db, r.location_id, sku_id, -take)
            need -= take
        if not need:
            break
    if need:   # stock existed before locations were tracked for it
        raise LocationError(f"las ubicaciones del SKU {sku_id} no cuadran con la existencia")


async def move(db: AsyncSession, sku_id: int, from_id: int, to_id: int, qty: int) -> None:
    if qty <= 0 or from_id == to_id:
        raise LocationError("cantidad o ubicaciones no válidas")
    to = await db.get(Location, to_id)
    if to is None or not to.active or to.kind == "drawer":
        raise LocationError("el destino debe ser una pila, carpeta o vitrina activa")
    await _add(db, from_id, sku_id, -qty)
    await _add(db, to_id, sku_id, qty)


async def next_drawer_code(db: AsyncSession) -> str:
    codes = (await db.execute(select(Location.code).where(Location.kind == "drawer"))).scalars().all()
    n = max((int(c[1:]) for c in codes if c[1:].isdigit()), default=0) + 1
    return f"D{n:02d}"


async def next_stack_code(db: AsyncSession, drawer: Location) -> str:
    codes = (await db.execute(select(Location.code).where(Location.parent_id == drawer.id))).scalars().all()
    n = max((int(c.rsplit("-S", 1)[1]) for c in codes if "-S" in c and c.rsplit("-S", 1)[1].isdigit()), default=0) + 1
    return f"{drawer.code}-S{n:02d}"


async def next_binder_code(db: AsyncSession) -> str:
    codes = (await db.execute(select(Location.code).where(Location.kind.in_(("binder", "case"))))).scalars().all()
    n = max((int(c[1:]) for c in codes if c[1:].isdigit()), default=0) + 1
    return f"B{n:02d}"


async def where(db: AsyncSession, sku_ids: list[int]) -> dict[int, list[dict]]:
    if not sku_ids:
        return {}
    rows = (await db.execute(select(LocationStock, Location).join(Location, Location.id == LocationStock.location_id)
                             .where(LocationStock.sku_id.in_(sku_ids)).order_by(Location.code))).all()
    out: dict[int, list[dict]] = {}
    for s, l in rows:
        out.setdefault(s.sku_id, []).append({"location_id": l.id, "code": l.code, "label": l.label, "kind": l.kind, "qty": s.qty})
    return out


async def mismatches(db: AsyncSession) -> list[tuple[int, int, int]]:
    """(sku_id, quantity, located) for tracked singles where the invariant is broken. Empty = healthy."""
    rows = (await db.execute(text(
        "SELECT s.id, s.quantity, COALESCE((SELECT SUM(qty) FROM location_stock ls WHERE ls.sku_id = s.id), 0) "
        "FROM sku s WHERE s.category_id = 'single' AND s.tracked = 1"))).all()
    return [(a, b, c) for a, b, c in rows if b != c]


async def counts(db: AsyncSession) -> dict[int, tuple[int, int]]:
    """location_id -> (distinct skus, units)."""
    return {lid: (n, u) for lid, n, u in (await db.execute(select(LocationStock.location_id, func.count(), func.sum(LocationStock.qty))
                                                            .group_by(LocationStock.location_id))).all()}
