"""Locations API (E5 task 8): drawers, stacks, binders; where a card is; move units between places."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.location import Location
from app.models.sku import Sku
from app.security.deps import Actor, actor
from app.services import locations as loc
from app.services.audit import log_action
from app.settings_registry import get_setting

router = APIRouter(prefix="/api/v1/locations", tags=["locations"])


def _d(l: Location, c: tuple[int, int] | None = None) -> dict:
    return {"id": l.id, "kind": l.kind, "parent_id": l.parent_id, "code": l.code, "label": l.label, "game_id": l.game_id,
            "tier": l.tier, "active": l.active, "skus": (c or (0, 0))[0], "units": (c or (0, 0))[1]}


@router.get("")
async def tree(db: AsyncSession = Depends(get_db)):
    await loc.holding(db)
    await db.commit()
    rows = (await db.execute(select(Location).order_by(Location.code))).scalars().all()
    counts = await loc.counts(db)
    cap, refill = int(await get_setting(db, "stack_capacity")), int(await get_setting(db, "stack_refill_below"))
    out = [_d(l, counts.get(l.id)) for l in rows]
    for o in out:
        if o["kind"] == "stack":
            o["state"] = "full" if o["units"] >= cap else "refill" if o["units"] < refill else "ok"
    return {"locations": out, "stack_capacity": cap, "stack_refill_below": refill,
            "drawer_capacity": int(await get_setting(db, "drawer_capacity"))}


class NewLocation(BaseModel):
    kind: str = Field(..., pattern="^(drawer|stack|binder|case)$")
    parent_id: int | None = None
    label: str | None = Field(None, max_length=80)
    game_id: str | None = None
    tier: str | None = Field(None, pattern="^(special|super)$")


@router.post("", status_code=201)
async def create(body: NewLocation, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    parent = None
    if body.kind == "stack":
        parent = await db.get(Location, body.parent_id) if body.parent_id else None
        if parent is None or parent.kind != "drawer":
            raise HTTPException(422, "una pila va dentro de un cajón")
        code = await loc.next_stack_code(db, parent)
    elif body.kind == "drawer":
        code = await loc.next_drawer_code(db)
    else:
        code = await loc.next_binder_code(db)
    l = Location(kind=body.kind, parent_id=parent.id if parent else None, code=code, label=(body.label or "").strip() or None,
                 game_id=body.game_id or (parent.game_id if parent else None), tier=body.tier)
    db.add(l)
    await db.flush()
    await log_action(db, "location", l.id, "create", {"code": code, "label": l.label}, actor=who)
    await db.commit()
    return _d(l)


class EditLocation(BaseModel):
    label: str | None = Field(None, max_length=80)
    game_id: str | None = None
    tier: str | None = Field(None, pattern="^(special|super)$")
    active: bool | None = None


@router.patch("/{lid}")
async def edit(lid: int, body: EditLocation, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    l = await db.get(Location, lid)
    if l is None:
        raise HTTPException(404, "ubicación no encontrada")
    if l.kind == "holding":
        raise HTTPException(409, "«Sin ubicar» no se edita")
    data = body.model_dump(exclude_unset=True)
    if data.get("active") is False and (await loc.counts(db)).get(l.id, (0, 0))[1]:
        raise HTTPException(409, "la ubicación todavía tiene cartas; muévelas primero")
    for k, v in data.items():
        setattr(l, k, v)
    await log_action(db, "location", l.id, "update", data, actor=who)
    await db.commit()
    return _d(l)


@router.get("/{lid}/contents")
async def contents(lid: int, db: AsyncSession = Depends(get_db)):
    from app.models.location import LocationStock
    rows = (await db.execute(select(LocationStock, Sku).join(Sku, Sku.id == LocationStock.sku_id)
                             .where(LocationStock.location_id == lid).order_by(Sku.name))).all()
    return [{"sku_id": s.id, "code": s.code, "name": s.name, "qty": ls.qty, "shelf_price_cents": s.shelf_price_cents} for ls, s in rows]


@router.get("/sku/{sku_id}")
async def where(sku_id: int, db: AsyncSession = Depends(get_db)):
    return (await loc.where(db, [sku_id])).get(sku_id, [])


class Move(BaseModel):
    sku_id: int
    from_id: int
    to_id: int
    qty: int = Field(..., ge=1)


@router.post("/move")
async def move(body: Move, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    try:
        await loc.move(db, body.sku_id, body.from_id, body.to_id, body.qty)
    except loc.LocationError as exc:
        await db.rollback()
        raise HTTPException(409, str(exc))
    await log_action(db, "location", body.to_id, "move", body.model_dump(), actor=who)
    await db.commit()
    return (await loc.where(db, [body.sku_id])).get(body.sku_id, [])


class PlanIn(BaseModel):
    drawer_id: int
    game_id: str | None = None


@router.post("/plan")
async def plan(body: PlanIn, db: AsyncSession = Depends(get_db)):
    try:
        return await loc.plan(db, body.drawer_id, body.game_id)
    except loc.LocationError as exc:
        raise HTTPException(422, str(exc))


@router.post("/plan/apply")
async def apply_plan(body: PlanIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    try:
        p = await loc.apply_plan(db, body.drawer_id, body.game_id)
    except loc.LocationError as exc:
        await db.rollback()
        raise HTTPException(409, str(exc))
    await log_action(db, "location", body.drawer_id, "file", {"moved": p["moved"], "stacks": [s["code"] for s in p["stacks"]]}, actor=who)
    await db.commit()
    return p


@router.post("/auto-plan")
async def auto_plan(db: AsyncSession = Depends(get_db)):
    """Preview of «Acomodar todo»: nothing is saved."""
    return await loc.auto_plan(db, apply=False)


@router.post("/auto-plan/apply")
async def auto_plan_apply(db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    out = await loc.auto_plan(db, apply=True)
    await log_action(db, "location", 0, "auto_plan", {"moved": out["moved"], "new_drawers": len(out["new_drawers"]),
                                                      "new_binders": len(out["new_binders"])}, actor=who)
    await db.commit()
    return out


@router.post("/{lid}/disband")
async def disband(lid: int, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    try:
        n = await loc.disband(db, lid)
    except loc.LocationError as exc:
        await db.rollback()
        raise HTTPException(409, str(exc))
    await log_action(db, "location", lid, "disband", {"moved_to_sin_ubicar": n}, actor=who)
    await db.commit()
    return {"moved": n}


class AuditIn(BaseModel):
    codes: list[str] = Field(default_factory=list, max_length=5000)   # one entry per card scanned (SKU code or barcode)
    accept: list[int] | None = None                                   # sku ids whose difference is accepted; None = preview


async def _counted(db, codes: list[str]) -> tuple[dict[int, int], list[str]]:
    from app.services import skus as sku_svc
    counted: dict[int, int] = {}
    unknown, cache = [], {}
    for raw in codes:
        c = raw.strip()
        if not c:
            continue
        if c not in cache:
            s = await sku_svc.lookup(db, c)
            cache[c] = s.id if s else None
        if cache[c] is None:
            unknown.append(c)
        else:
            counted[cache[c]] = counted.get(cache[c], 0) + 1
    return counted, unknown


@router.post("/{lid}/audit")
async def audit(lid: int, body: AuditIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    """Scan every card in a stack or binder. Without `accept`: the differences. With it: apply the accepted ones."""
    l = await db.get(Location, lid)
    if l is None or l.kind not in ("stack", "binder", "case"):
        raise HTTPException(422, "solo se auditan pilas o carpetas")
    counted, unknown = await _counted(db, body.codes)
    if body.accept is None:
        rows = await loc.audit_diff(db, lid, counted)
        return {"rows": rows, "unknown": unknown, "scanned": sum(counted.values()),
                "differences": sum(1 for r in rows if r["diff"])}
    try:
        n = await loc.audit_apply(db, lid, counted, set(body.accept), staff_id=who.staff.id if who.staff else None)
    except Exception as exc:   # noqa: BLE001 — inventory or location errors become a message, nothing is half-applied
        await db.rollback()
        raise HTTPException(409, str(exc))
    await log_action(db, "location", lid, "audit", {"scanned": sum(counted.values()), "units_changed": n, "accepted": body.accept}, actor=who)
    await db.commit()
    return {"changed": n}


@router.get("/binder-report")
async def binder_report(db: AsyncSession = Depends(get_db)):
    return await loc.binder_report(db)


@router.get("/health/invariant")
async def invariant(db: AsyncSession = Depends(get_db)):
    bad = await loc.mismatches(db)
    return {"ok": not bad, "mismatches": [{"sku_id": a, "quantity": b, "located": c} for a, b, c in bad[:100]]}
