"""Singles inventory page API, backed by single SKUs (E1 task 5).

Keeps the response shape the Inventory page and add-card modal already use
(prices as MXN amounts, `is_foil`), so the page works unchanged until its
rewrite. The `id` is the SKU id.
"""
import csv
import io

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.audit import AuditLog
from app.models.card import Card
from app.models.catalog import CurrentPrice
from app.models.sku import Sku
from app.money import apply_rate, from_cents, to_cents
from app.pricing.effective import pick
from app.services import inventory as inv
from app.services import skus as sku_svc
from app.services.audit import log_action
from app.settings_registry import get_setting

router = APIRouter(prefix="/api/v1/inventory", tags=["inventory"])


def _money(cents):
    return float(from_cents(cents)) if cents is not None else None


async def _market_mxn(db, skus: list[Sku]) -> dict[int, int]:
    rate = await get_setting(db, "usd_to_mxn")
    rows = (await db.execute(select(CurrentPrice).where(
        CurrentPrice.subject_type == "card", CurrentPrice.subject_id.in_([s.card_id for s in skus])))).scalars().all()
    by_card: dict[str, list] = {}
    for r in rows:
        by_card.setdefault(r.subject_id, []).append(r)
    out = {}
    for s in skus:
        eff = next((p for p in pick(by_card.get(s.card_id, []), True) if p.finish == s.finish), None)
        if eff:
            out[s.id] = apply_rate(eff.usd_cents, rate)
    return out


async def _rows(db, skus: list[Sku]) -> list[dict]:
    cards = {c.id: c for c in (await db.execute(select(Card).where(Card.id.in_([s.card_id for s in skus])))).scalars()}
    market = await _market_mxn(db, skus)
    return [{
        "id": s.id, "code": s.code, "card_id": s.card_id, "card_name": cards[s.card_id].name_en if s.card_id in cards else s.name,
        "game_id": s.game_id, "set_id": cards[s.card_id].set_id if s.card_id in cards else None,
        "quantity": s.quantity, "reserved_quantity": s.reserved_quantity, "condition": s.condition,
        "language": s.language, "finish": s.finish, "is_foil": s.finish == "foil",
        "purchase_price": _money(s.cost_cents), "listed_price": _money(s.shelf_price_cents), "notes": s.notes,
        "available_online": s.available_online, "online_quantity": s.online_quantity,
        "image_url": cards[s.card_id].image_url_small if s.card_id in cards else None,
        "market_price": _money(market.get(s.id)),
    } for s in skus]


class InventoryCreate(BaseModel):
    card_id: str
    quantity: int = Field(1, ge=1)
    condition: str = Field("NM", pattern="^(NM|LP|MP|HP|DMG)$")
    language: str = "en"
    is_foil: bool = False
    purchase_price: float | None = Field(None, ge=0)
    listed_price: float | None = Field(None, ge=0)
    notes: str | None = None


class InventoryUpdate(BaseModel):
    quantity: int | None = Field(None, ge=0)
    purchase_price: float | None = Field(None, ge=0)
    listed_price: float | None = Field(None, ge=0)
    notes: str | None = None
    available_online: bool | None = None
    online_quantity: int | None = Field(None, ge=0)


@router.post("", status_code=201)
async def create_item(body: InventoryCreate, db: AsyncSession = Depends(get_db)):
    if await db.get(Card, body.card_id) is None:
        raise HTTPException(404, "card not found")
    sku = await sku_svc.add_single_stock(
        db, body.card_id, body.quantity, condition=body.condition, language=body.language,
        finish="foil" if body.is_foil else "normal", unit_cost_cents=to_cents(body.purchase_price),
        shelf_price_cents=to_cents(body.listed_price), ref_type="inventory_page")
    if body.notes:
        sku.notes = body.notes
    await log_action(db, "sku", sku.id, "receive", {"quantity": body.quantity})
    await db.commit()
    return (await _rows(db, [sku]))[0]


@router.get("")
async def list_items(q: str | None = None, game: str | None = None, condition: str | None = None,
                     page: int = Query(1, ge=1), per_page: int = Query(50, ge=1, le=200),
                     sort: str = "name", db: AsyncSession = Depends(get_db)):
    query = select(Sku).join(Card, Card.id == Sku.card_id).where(Sku.category_id == "single", Sku.active.is_(True),
                                                                  Sku.quantity > 0)
    if q:
        for word in q.split():
            query = query.where(Card.name_en.ilike(f"%{word}%"))
    if game:
        query = query.where(Sku.game_id == game)
    if condition:
        query = query.where(Sku.condition == condition)
    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    order = {"price": Sku.shelf_price_cents.desc().nullslast(), "quantity": Sku.quantity.desc()}.get(sort, Card.name_en)
    skus = (await db.execute(query.order_by(order).offset((page - 1) * per_page).limit(per_page))).scalars().all()
    return {"items": await _rows(db, skus), "total": total, "page": page, "per_page": per_page}


@router.post("/bulk-price-update")
async def bulk_price_update(db: AsyncSession = Depends(get_db)):
    """Set every stocked single's shelf price to its suggested price (E1 R4.3)."""
    skus = (await db.execute(select(Sku).where(Sku.category_id == "single", Sku.quantity > 0))).scalars().all()
    updated = 0
    for s in skus:
        sug = await sku_svc.price_suggestion(db, s)
        if sug["available"] and sug["shelf_price_cents"] != s.shelf_price_cents:
            s.shelf_price_cents = sug["shelf_price_cents"]
            updated += 1
    await log_action(db, "sku", 0, "bulk_price_update", {"updated": updated})
    await db.commit()
    return {"updated": updated, "total": len(skus)}


@router.get("/export/csv")
async def export_csv(db: AsyncSession = Depends(get_db)):
    skus = (await db.execute(select(Sku).where(Sku.category_id == "single", Sku.quantity > 0).order_by(Sku.name))).scalars().all()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["code", "card_id", "name", "game", "condition", "language", "finish", "quantity", "reserved",
                "cost_mxn", "shelf_price_mxn", "market_mxn"])
    for r in await _rows(db, skus):
        w.writerow([r["code"], r["card_id"], r["card_name"], r["game_id"], r["condition"], r["language"], r["finish"],
                    r["quantity"], r["reserved_quantity"], r["purchase_price"], r["listed_price"], r["market_price"]])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=inventory.csv"})


@router.get("/valuation")
async def valuation(db: AsyncSession = Depends(get_db)):
    """All stocked SKUs: cost, shelf and market value in MXN cents, by game."""
    skus = (await db.execute(select(Sku).where(Sku.tracked.is_(True), Sku.quantity > 0))).scalars().all()
    market = await _market_mxn(db, [s for s in skus if s.card_id])
    by_game: dict[str, dict] = {}
    totals = {"cost_cents": 0, "shelf_cents": 0, "market_cents": 0, "units": 0, "skus": 0}
    for s in skus:
        g = by_game.setdefault(s.game_id or "other", {"cost_cents": 0, "shelf_cents": 0, "market_cents": 0, "units": 0, "skus": 0})
        for bucket in (g, totals):
            bucket["cost_cents"] += (s.cost_cents or 0) * s.quantity
            bucket["shelf_cents"] += (s.shelf_price_cents or 0) * s.quantity
            bucket["market_cents"] += market.get(s.id, 0) * s.quantity
            bucket["units"] += s.quantity
            bucket["skus"] += 1
    return {"totals": totals, "by_game": by_game}


@router.get("/audit-log")
async def audit_log(limit: int = Query(50, le=200), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit))).scalars()
    return [{"id": r.id, "entity_type": r.entity_type, "entity_id": r.entity_id, "action": r.action,
             "changes": r.changes, "user": r.user, "created_at": r.created_at.isoformat() if r.created_at else None}
            for r in rows]


async def _single(db, item_id: int) -> Sku:
    sku = await db.get(Sku, item_id)
    if sku is None or sku.category_id != "single":
        raise HTTPException(404, "inventory item not found")
    return sku


@router.get("/{item_id}")
async def get_item(item_id: int, db: AsyncSession = Depends(get_db)):
    return (await _rows(db, [await _single(db, item_id)]))[0]


@router.patch("/{item_id}")
async def update_item(item_id: int, body: InventoryUpdate, db: AsyncSession = Depends(get_db)):
    sku = await _single(db, item_id)
    data = body.model_dump(exclude_unset=True)
    try:
        if "quantity" in data:
            await inv.set_counted(db, sku.id, data.pop("quantity"), ref_type="inventory_page")
            await db.refresh(sku)
        if "purchase_price" in data:
            sku.cost_cents = to_cents(data.pop("purchase_price"))
        if "listed_price" in data:
            sku.shelf_price_cents = to_cents(data.pop("listed_price"))
        await sku_svc.update_sku(db, sku, data)
    except (inv.InventoryError, sku_svc.SkuError) as exc:
        await db.rollback()
        raise HTTPException(422, str(exc))
    await log_action(db, "sku", sku.id, "update", body.model_dump(exclude_unset=True))
    await db.commit()
    await db.refresh(sku)
    return (await _rows(db, [sku]))[0]


@router.delete("/{item_id}", status_code=204)
async def delete_item(item_id: int, db: AsyncSession = Depends(get_db)):
    """Removes the copies from stock (adjust to 0); the SKU and its history stay."""
    sku = await _single(db, item_id)
    try:
        if sku.reserved_quantity:
            raise inv.InventoryError("this card is reserved by an online order")
        await inv.set_counted(db, sku.id, 0, ref_type="inventory_page", note="removed from inventory page")
    except inv.InventoryError as exc:
        await db.rollback()
        raise HTTPException(409, str(exc))
    await log_action(db, "sku", sku.id, "remove")
    await db.commit()
