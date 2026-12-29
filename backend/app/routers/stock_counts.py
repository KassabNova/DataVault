"""Stock counts (E6 R4). Staff routes."""
import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.account import StaffUser
from app.models.game import CardSet
from app.models.ops import StockCount, StockCountLine
from app.models.sku import Sku, SkuCategory
from app.security.deps import Actor, actor, require_staff
from app.services import stock_counts as svc
from app.services.audit import log_action
from app.services.skus import describe

router = APIRouter(prefix="/api/v1/stock-counts", tags=["stock counts"])


async def _get(db, count_id: int) -> StockCount:
    c = await db.get(StockCount, count_id)
    if c is None:
        raise HTTPException(404, "conteo no encontrado")
    return c


async def _scope_label(db, scope: dict) -> str:
    parts = []
    if scope.get("category"):
        cat = await db.get(SkuCategory, scope["category"])
        parts.append(cat.name if cat else scope["category"])
    if scope.get("game"):
        parts.append(scope["game"])
    if scope.get("set_id"):
        s = await db.get(CardSet, scope["set_id"])
        parts.append(s.name if s else scope["set_id"])
    return " · ".join(parts) or "Toda la tienda"


async def _summary(db, c: StockCount) -> dict:
    names = dict((await db.execute(select(StaffUser.id, StaffUser.name).where(
        StaffUser.id.in_([i for i in (c.started_by, c.closed_by) if i])))).all())
    counted = (await db.execute(select(func.count(), func.coalesce(func.sum(StockCountLine.counted_qty), 0))
                                .where(StockCountLine.count_id == c.id))).one()
    scope = json.loads(c.scope)
    iso = lambda d: d.isoformat() if d else None  # noqa: E731
    return {"id": c.id, "name": c.name, "status": c.status, "scope": scope, "scope_label": await _scope_label(db, scope),
            "started_at": iso(c.started_at), "closed_at": iso(c.closed_at), "started_by_name": names.get(c.started_by),
            "closed_by_name": names.get(c.closed_by), "lines": counted[0], "units": counted[1],
            "summary": json.loads(c.summary) if c.summary else None}


async def _detail(db, c: StockCount) -> dict:
    out = await _summary(db, c)
    lines = (await db.execute(select(StockCountLine).where(StockCountLine.count_id == c.id)
                              .order_by(StockCountLine.counted_at.desc()))).scalars().all()
    skus = {s.id: s for s in (await db.execute(select(Sku).where(Sku.id.in_([l.sku_id for l in lines])))).scalars()}
    desc = {d["id"]: d for d in await describe(db, list(skus.values()))}
    out["lines_detail"] = [{
        "sku_id": l.sku_id, "code": desc[l.sku_id]["code"], "name": desc[l.sku_id]["name"],
        "image_url": desc[l.sku_id]["image_url"], "expected": l.expected_qty, "counted": l.counted_qty,
        "difference": l.counted_qty - l.expected_qty, "live": skus[l.sku_id].quantity,
        "moved_since": skus[l.sku_id].quantity - l.expected_qty if c.status == "open" else 0,
        "applied": l.applied_delta, "counted_at": l.counted_at.isoformat() if l.counted_at else None,
    } for l in lines]
    if c.status == "open":
        rest = await svc.uncounted(db, c)
        out["uncounted"] = [{"sku_id": d["id"], "code": d["code"], "name": d["name"], "quantity": d["quantity"],
                             "image_url": d["image_url"]} for d in await describe(db, rest)]
    return out


class StartIn(BaseModel):
    name: str = ""
    category: str | None = None
    game: str | None = None
    set_id: str | None = None


@router.post("", status_code=201)
async def start(body: StartIn, db: AsyncSession = Depends(get_db), staff: StaffUser = Depends(require_staff),
                who: Actor = Depends(actor)):
    if body.category and await db.get(SkuCategory, body.category) is None:
        raise HTTPException(422, "categoría desconocida")
    if body.set_id and await db.get(CardSet, body.set_id) is None:
        raise HTTPException(422, "set desconocido")
    c = await svc.start(db, body.name, body.model_dump(exclude={"name"}), staff.id)
    await log_action(db, "stock_count", c.id, "start", json.loads(c.scope), actor=who)
    await db.commit()
    return await _detail(db, c)


@router.get("")
async def list_counts(db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(StockCount).order_by(StockCount.id.desc()).limit(100))).scalars().all()
    return [await _summary(db, c) for c in rows]


@router.get("/{count_id}")
async def get_count(count_id: int, db: AsyncSession = Depends(get_db)):
    return await _detail(db, await _get(db, count_id))


class LineIn(BaseModel):
    sku_id: int | None = None
    code: str | None = None
    counted: int | None = Field(None, ge=0)
    add: int | None = Field(None, ge=1, le=1000)


@router.post("/{count_id}/lines")
async def record(count_id: int, body: LineIn, db: AsyncSession = Depends(get_db), staff: StaffUser = Depends(require_staff)):
    """`code` (barcode or SKU code) adds one per scan; `counted` sets the number."""
    c = await _get(db, count_id)
    try:
        line = await svc.record(db, c, staff.id, sku_id=body.sku_id, code=body.code, counted=body.counted, add=body.add)
    except svc.CountError as exc:
        raise HTTPException(409, str(exc))
    await db.commit()
    sku = await db.get(Sku, line.sku_id)
    return {"sku_id": sku.id, "code": sku.code, "name": sku.name, "counted": line.counted_qty, "expected": line.expected_qty}


@router.delete("/{count_id}/lines/{sku_id}", status_code=204)
async def remove_line(count_id: int, sku_id: int, db: AsyncSession = Depends(get_db)):
    try:
        await svc.remove_line(db, await _get(db, count_id), sku_id)
    except svc.CountError as exc:
        raise HTTPException(409, str(exc))
    await db.commit()


class CloseIn(BaseModel):
    zero_uncounted: bool = False


@router.post("/{count_id}/close")
async def close(count_id: int, body: CloseIn, db: AsyncSession = Depends(get_db),
                staff: StaffUser = Depends(require_staff), who: Actor = Depends(actor)):
    c = await _get(db, count_id)
    try:
        summary = await svc.close(db, c, staff.id, zero_uncounted=body.zero_uncounted)
    except svc.CountError as exc:
        await db.rollback()
        raise HTTPException(409, str(exc))
    await log_action(db, "stock_count", c.id, "close", summary, actor=who)
    await db.commit()
    return await _detail(db, c)


@router.post("/{count_id}/cancel")
async def cancel(count_id: int, db: AsyncSession = Depends(get_db), staff: StaffUser = Depends(require_staff)):
    c = await _get(db, count_id)
    try:
        await svc.cancel(db, c, staff.id)
    except svc.CountError as exc:
        raise HTTPException(409, str(exc))
    await db.commit()
    return await _summary(db, c)
