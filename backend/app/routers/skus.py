"""SKU API (E1 task 4). Staff routes; protection comes with E0 task 7."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.games import enabled_game_ids
from app.security.deps import require_owner
from app.database import get_db
from app.models.sku import Sku, SkuCategory, StockMovement, TaxCategory
from app.routers.catalog import with_prices
from app.services import inventory
from app.services import skus as svc
from app.services.search import search_fts
from app.models.card import Card

router = APIRouter(prefix="/api/v1", tags=["skus"])


def _error(exc: Exception):
    if isinstance(exc, svc.DuplicateSingle):
        raise HTTPException(409, {"message": str(exc), "sku_id": exc.sku_id})
    if isinstance(exc, inventory.InsufficientStock):
        raise HTTPException(409, str(exc))
    raise HTTPException(422, str(exc))


async def _get(db: AsyncSession, sku_id: int) -> Sku:
    sku = await db.get(Sku, sku_id)
    if sku is None:
        raise HTTPException(404, "SKU not found")
    return sku


class SkuCreate(BaseModel):
    source: str = "scratch"
    category_id: str | None = None
    name: str | None = None
    game_id: str | None = None
    card_id: str | None = None
    condition: str | None = None
    language: str | None = None
    finish: str | None = None
    catalog_product_id: str | None = None
    tax_category_id: str | None = None
    shelf_price_cents: int | None = Field(None, ge=0)
    net_price_cents: int | None = Field(None, ge=0)
    cost_cents: int | None = Field(None, ge=0)
    tracked: bool | None = None
    low_stock_threshold: int | None = Field(None, ge=0)
    barcodes: list[str] = []
    quantity: int = Field(0, ge=0)
    available_online: bool = False
    image_url: str | None = None
    quick_button: bool = False
    quick_sort: int | None = None
    notes: str | None = None


@router.get("/skus")
async def list_skus(category: str | None = None, game: str | None = None, q: str | None = None,
                    low_stock: bool = False, online: bool | None = None, active: bool | None = True,
                    in_stock: bool = False, quick: bool = False, page: int = Query(1, ge=1),
                    per_page: int = Query(50, ge=1, le=200), db: AsyncSession = Depends(get_db)):
    query = svc.list_query(category, game, q, low_stock, online, active, in_stock)
    if quick:  # POS quick-button grid
        query = query.where(Sku.quick_button.is_(True))
    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    order = (Sku.quick_sort.is_(None), Sku.quick_sort, Sku.name) if quick else (Sku.name,)
    rows = (await db.execute(query.order_by(*order).offset((page - 1) * per_page).limit(per_page))).scalars().all()
    return {"total": total, "items": await svc.describe(db, rows)}


@router.post("/skus", status_code=201)
async def create_sku(body: SkuCreate, db: AsyncSession = Depends(get_db)):
    data = body.model_dump(exclude_none=True)
    try:
        sku = await svc.create_sku(db, data)
    except (svc.SkuError, inventory.InventoryError) as exc:
        await db.rollback()
        _error(exc)
    await db.commit()
    return (await svc.describe(db, [sku]))[0]


@router.get("/skus/lookup")
async def lookup_sku(code: str = Query(..., min_length=1), db: AsyncSession = Depends(get_db)):
    sku = await svc.lookup(db, code)
    if sku is None:
        raise HTTPException(404, "no SKU with that barcode or code")
    return (await svc.describe(db, [sku]))[0]


@router.get("/skus/search")
async def pos_search(q: str = Query(..., min_length=1), game: str | None = None, include_cards: bool = True,
                     limit: int = Query(20, ge=1, le=50), db: AsyncSession = Depends(get_db)):
    """POS search: sellable SKUs by name, code or barcode, plus catalog cards for
    singles that aren't in stock yet (to create the SKU on the fly)."""
    exact = await svc.lookup(db, q)
    rows = [exact] if exact and exact.active else []
    query = svc.list_query(game=game, q=q, active=True, in_stock=True).order_by(Sku.name).limit(limit)
    rows += [s for s in (await db.execute(query)).scalars() if not exact or s.id != exact.id]
    cards = []
    if include_cards and len(q) >= 2 and not exact:
        enabled = await enabled_game_ids(db)
        if game and game not in enabled:
            enabled = set()
        hits = await search_fts(db, q, game=game, limit=10, games=enabled) if enabled else []
        found = (await db.execute(select(Card).where(Card.id.in_([h["card_id"] for h in hits]),
                                                     Card.delisted_at.is_(None)))).scalars().all()
        order = {h["card_id"]: i for i, h in enumerate(hits)}
        cards = await with_prices(db, sorted(found, key=lambda c: order[c.id]))
        stocked = {}
        for s in (await db.execute(select(Sku).where(Sku.card_id.in_([c["id"] for c in cards])))).scalars():
            stocked.setdefault(s.card_id, []).append(s.id)
        for c in cards:
            c["sku_ids"] = stocked.get(c["id"], [])
    return {"skus": await svc.describe(db, rows[:limit]), "cards": cards}


@router.get("/skus/{sku_id}")
async def get_sku(sku_id: int, movements: int = Query(50, ge=0, le=500), db: AsyncSession = Depends(get_db)):
    sku = await _get(db, sku_id)
    out = (await svc.describe(db, [sku]))[0]
    rows = (await db.execute(select(StockMovement).where(StockMovement.sku_id == sku_id)
                             .order_by(StockMovement.id.desc()).limit(movements))).scalars().all()
    out["movements"] = [{"id": m.id, "delta": m.delta, "reserved_delta": m.reserved_delta,
                         "quantity_after": m.quantity_after, "reason": m.reason, "ref_type": m.ref_type,
                         "ref_id": m.ref_id, "unit_cost_cents": m.unit_cost_cents, "note": m.note,
                         "created_at": m.created_at.isoformat() if m.created_at else None} for m in rows]
    return out


@router.patch("/skus/{sku_id}")
async def update_sku(sku_id: int, body: dict, db: AsyncSession = Depends(get_db)):
    sku = await _get(db, sku_id)
    try:
        await svc.update_sku(db, sku, body)
    except svc.SkuError as exc:
        await db.rollback()
        _error(exc)
    await db.commit()
    return (await svc.describe(db, [sku]))[0]


class Receive(BaseModel):
    quantity: int = Field(..., gt=0)
    unit_cost_cents: int | None = Field(None, ge=0)
    note: str | None = None


@router.post("/skus/{sku_id}/receive")
async def receive(sku_id: int, body: Receive, db: AsyncSession = Depends(get_db)):
    await _get(db, sku_id)
    try:
        await inventory.receive(db, sku_id, body.quantity, unit_cost_cents=body.unit_cost_cents, note=body.note)
    except inventory.InventoryError as exc:
        await db.rollback()
        _error(exc)
    await db.commit()
    return (await svc.describe(db, [await _get(db, sku_id)]))[0]


class Adjust(BaseModel):
    delta: int
    reason: str
    note: str | None = None


@router.post("/skus/{sku_id}/adjust")
async def adjust(sku_id: int, body: Adjust, db: AsyncSession = Depends(get_db)):
    await _get(db, sku_id)
    try:
        await inventory.adjust(db, sku_id, body.delta, body.reason, note=body.note)
    except inventory.InventoryError as exc:
        await db.rollback()
        _error(exc)
    await db.commit()
    sku = await _get(db, sku_id)
    await db.refresh(sku)
    return (await svc.describe(db, [sku]))[0]


@router.get("/skus/{sku_id}/price-suggestion")
async def price_suggestion(sku_id: int, db: AsyncSession = Depends(get_db)):
    return await svc.price_suggestion(db, await _get(db, sku_id))


# --- categories ---------------------------------------------------------------

@router.get("/tax-categories")
async def list_tax_categories(db: AsyncSession = Depends(get_db)):
    return [{"id": t.id, "name": t.name, "rate_bp": t.rate_bp, "price_mode": t.price_mode, "active": t.active}
            for t in (await db.execute(select(TaxCategory).order_by(TaxCategory.id))).scalars()]


class TaxUpdate(BaseModel):
    name: str | None = None
    rate_bp: int | None = Field(None, ge=0, le=10000)
    active: bool | None = None


@router.patch("/tax-categories/{tax_id}", dependencies=[Depends(require_owner)])
async def update_tax_category(tax_id: str, body: TaxUpdate, db: AsyncSession = Depends(get_db)):
    from app.services.audit import log_action
    tax = await db.get(TaxCategory, tax_id)
    if tax is None:
        raise HTTPException(404, "tax category not found")
    changes = body.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(tax, k, v)
    await log_action(db, "tax_category", 0, "update", {"id": tax_id, **changes})
    await db.commit()
    return {"id": tax.id, "name": tax.name, "rate_bp": tax.rate_bp, "price_mode": tax.price_mode, "active": tax.active}


@router.get("/sku-categories")
async def list_sku_categories(db: AsyncSession = Depends(get_db)):
    return [{"id": c.id, "name": c.name, "default_tax_category_id": c.default_tax_category_id,
             "tracked_default": c.tracked_default, "sort": c.sort}
            for c in (await db.execute(select(SkuCategory).order_by(SkuCategory.sort))).scalars()]


class CategoryUpdate(BaseModel):
    name: str | None = None
    default_tax_category_id: str | None = None
    tracked_default: bool | None = None


@router.patch("/sku-categories/{category_id}", dependencies=[Depends(require_owner)])
async def update_sku_category(category_id: str, body: CategoryUpdate, db: AsyncSession = Depends(get_db)):
    from app.services.audit import log_action
    cat = await db.get(SkuCategory, category_id)
    if cat is None:
        raise HTTPException(404, "category not found")
    changes = body.model_dump(exclude_none=True)
    if "default_tax_category_id" in changes and await db.get(TaxCategory, changes["default_tax_category_id"]) is None:
        raise HTTPException(422, "unknown tax category")
    for k, v in changes.items():
        setattr(cat, k, v)
    await log_action(db, "sku_category", 0, "update", {"id": category_id, **changes})
    await db.commit()
    return {"id": cat.id, "name": cat.name, "default_tax_category_id": cat.default_tax_category_id,
            "tracked_default": cat.tracked_default, "sort": cat.sort}
