"""SKU API (E1 task 4). Staff routes; protection comes with E0 task 7."""
import csv
import io

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.games import enabled_game_ids
from app.security.deps import Actor, actor, require_owner
from app.settings_registry import get_setting
from app.services.audit import log_action
from app.database import get_db
from app.models.sku import Sku, SkuBarcode, SkuCategory, StockMovement, TaxCategory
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
    marks: list[str] = []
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
    price_basis: str | None = Field(None, pattern="^(market|cost)$")
    markup_bp: int | None = Field(None, ge=-9000, le=100000)
    made_to_order: bool = False
    lead_time_days: int | None = Field(None, ge=0, le=120)
    subtype: str | None = Field(None, pattern="^(inserto|organizador|pieza)$")


SORTS = {"name": (Sku.name,), "recent": (Sku.id.desc(),), "quantity": (Sku.quantity.desc(), Sku.name),
         "price_desc": (Sku.shelf_price_cents.desc().nullslast(), Sku.name),
         "price_asc": (Sku.shelf_price_cents.asc().nullslast(), Sku.name)}


@router.get("/skus")
async def list_skus(category: str | None = None, game: str | None = None, q: str | None = None,
                    low_stock: bool = False, online: bool | None = None, active: bool | None = True,
                    in_stock: bool = False, quick: bool = False, condition: str | None = None, sort: str = "name",
                    market: bool = False, page: int = Query(1, ge=1),
                    per_page: int = Query(50, ge=1, le=200), db: AsyncSession = Depends(get_db)):
    """`market=true` adds set, number, rarity and market price (singles page)."""
    query = svc.list_query(category, game, q, low_stock, online, active, in_stock)
    if quick:  # POS quick-button grid
        query = query.where(Sku.quick_button.is_(True))
    if condition:
        query = query.where(Sku.condition == condition)
    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    order = (Sku.quick_sort.is_(None), Sku.quick_sort, Sku.name) if quick else SORTS.get(sort, SORTS["name"])
    rows = (await db.execute(query.order_by(*order).offset((page - 1) * per_page).limit(per_page))).scalars().all()
    items = await svc.describe(db, rows)
    if market:
        extra = await svc.singles_extra(db, rows)
        for item in items:
            item.update(extra.get(item["id"], {}))
    return {"total": total, "items": items}


class SingleReceive(BaseModel):
    card_id: str
    quantity: int = Field(1, ge=1)
    condition: str = Field("NM", pattern="^(NM|LP|MP|HP|DMG)$")
    language: str = "en"
    finish: str = Field("normal", pattern="^(normal|foil|etched)$")
    unit_cost_cents: int | None = Field(None, ge=0)
    shelf_price_cents: int | None = Field(None, ge=0)


@router.post("/skus/receive-single")
async def receive_single(body: SingleReceive, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    """Add copies of a card: finds or creates the SKU for (card, condition,
    language, finish). With no shelf price, a new SKU gets the suggested one."""
    if await db.get(Card, body.card_id) is None:
        raise HTTPException(404, "card not found")
    try:
        sku = await svc.add_single_stock(db, body.card_id, body.quantity, condition=body.condition,
                                         language=body.language, finish=body.finish,
                                         unit_cost_cents=body.unit_cost_cents,
                                         shelf_price_cents=body.shelf_price_cents, ref_type="singles_page")
        if sku.shelf_price_cents is None:
            sug = await svc.price_suggestion(db, sku)
            if sug["available"]:
                sku.shelf_price_cents = sug["shelf_price_cents"]
    except (svc.SkuError, inventory.InventoryError) as exc:
        await db.rollback()
        _error(exc)
    await log_action(db, "sku", sku.id, "receive", {"quantity": body.quantity}, actor=who)
    await db.commit()
    return (await svc.describe(db, [sku]))[0]


class Reprice(BaseModel):
    sku_ids: list[int] | None = None  # default: every stocked single


class PriceCheck(BaseModel):
    sku_ids: list[int] = Field(..., max_length=500)


@router.post("/skus/price-check")
async def price_check_endpoint(body: PriceCheck, db: AsyncSession = Depends(get_db)):
    """Suggested vs current shelf price for a page of SKUs, flagged past `price_alert_pct` either way."""
    from app.services import price_check
    skus = (await db.execute(select(Sku).where(Sku.id.in_(body.sku_ids)))).scalars().all()
    return {"alert_pct": int(await get_setting(db, "price_alert_pct")), "rows": await price_check.check(db, list(skus))}


@router.post("/skus/reprice")
async def reprice(body: Reprice, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    """Set shelf prices to the suggested price (E1 R4.3). Prices never change by themselves."""
    query = select(Sku).where(Sku.id.in_(body.sku_ids)) if body.sku_ids else \
        select(Sku).where(Sku.category_id == "single", Sku.quantity > 0)
    skus = (await db.execute(query)).scalars().all()
    updated = 0
    for s in skus:
        sug = await svc.price_suggestion(db, s)
        if sug["available"] and sug["shelf_price_cents"] != s.shelf_price_cents:
            s.shelf_price_cents = sug["shelf_price_cents"]
            updated += 1
        from app.services import price_check
        if body.sku_ids:   # a hand-picked list: refresh their Dashboard rows now
            await price_check.refresh_one(db, s)
    await log_action(db, "sku", 0, "reprice", {"updated": updated, "checked": len(skus)}, actor=who)
    await db.commit()
    return {"updated": updated, "checked": len(skus)}


class RepriceIds(BaseModel):
    sku_ids: list[int] = Field(default_factory=list, max_length=5000)


@router.get("/skus/repricing")
async def repricing_list(flag: str | None = None, q: str | None = None, game: str | None = None,
                         db: AsyncSession = Depends(get_db)):
    """E4 R9: SKUs whose suggested price is off by more than the threshold, from the nightly check."""
    from app.services import price_check
    return await price_check.review(db, flag, q, game)


@router.post("/skus/repricing/accept")
async def repricing_accept(body: RepriceIds, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    from app.services import price_check
    out = await price_check.accept(db, body.sku_ids, who)
    await db.commit()
    return out


@router.post("/skus/repricing/dismiss")
async def repricing_dismiss(body: RepriceIds, db: AsyncSession = Depends(get_db)):
    from app.services import price_check
    n = await price_check.dismiss(db, body.sku_ids)
    await db.commit()
    return {"dismissed": n}


@router.get("/skus/export.csv")
async def export_csv(category: str | None = None, db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(svc.list_query(category=category, in_stock=True).order_by(Sku.category_id, Sku.name))).scalars().all()
    items = await svc.describe(db, rows)
    extra = await svc.singles_extra(db, rows)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["codigo", "categoria", "nombre", "juego", "condicion", "idioma", "acabado", "existencia", "apartado",
                "costo", "precio", "mercado"])
    peso = lambda c: f"{c / 100:.2f}" if c is not None else ""  # noqa: E731
    for it in items:
        w.writerow([it["code"], it["category_id"], it["name"], it["game_id"] or "", it["condition"] or "",
                    it["language"] or "", it["finish"] or "", it["quantity"], it["reserved_quantity"],
                    peso(it["cost_cents"]), peso(it["shelf_price_cents"]),
                    peso(extra.get(it["id"], {}).get("market_mxn_cents"))])
    return Response("\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="inventario.csv"'})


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
    if {"shelf_price_cents", "price_basis", "markup_bp", "tax_category_id", "active"} & set(body):
        from app.services import price_check
        await price_check.refresh_one(db, sku)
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
async def price_suggestion(sku_id: int, basis: str | None = Query(None, pattern="^(market|cost)$"),
                           markup_bp: int | None = Query(None, ge=-9000, le=100000), use_config: bool = False,
                           tax_category_id: str | None = None, cost_cents: int | None = Query(None, ge=0),
                           db: AsyncSession = Depends(get_db)):
    """Breakdown of the suggested price. Query values preview a change without saving it;
    `use_config=true` previews the configured markup instead of the item's own."""
    over: dict = {}
    if basis:
        over["basis"] = basis
    if use_config:
        over["markup_bp"] = None
    elif markup_bp is not None:
        over["markup_bp"] = markup_bp
    if tax_category_id:
        over["tax_category_id"] = tax_category_id
    if cost_cents is not None:
        over["cost_cents"] = cost_cents
    try:
        return await svc.price_suggestion(db, await _get(db, sku_id), **over)
    except svc.SkuError as exc:
        _error(exc)


class PricePreview(BaseModel):
    category_id: str
    game_id: str | None = None
    card_id: str | None = None
    catalog_product_id: str | None = None
    finish: str | None = None
    cost_cents: int | None = Field(None, ge=0)
    tax_category_id: str | None = None
    basis: str | None = Field(None, pattern="^(market|cost)$")
    markup_bp: int | None = Field(None, ge=-9000, le=100000)


@router.post("/skus/price-preview")
async def price_preview(body: PricePreview, db: AsyncSession = Depends(get_db)):
    """Same breakdown for a product that doesn't exist yet (the create form)."""
    if await db.get(SkuCategory, body.category_id) is None:
        raise HTTPException(422, "unknown category")
    game_id = body.game_id
    if body.catalog_product_id and not game_id:
        from app.models.catalog import CatalogProduct
        p = await db.get(CatalogProduct, body.catalog_product_id)
        game_id = p.game_id if p else None
    try:
        return await svc.price_breakdown(db, **{**body.model_dump(), "game_id": game_id})
    except svc.SkuError as exc:
        _error(exc)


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


# ---- owner: delete a product created by mistake -----------------------------------------------
# Only for a SKU nothing else points at (no sale, order, trade-in, count, scan or event). One with
# history must be deactivated instead, so past receipts and reports keep their lines.
_OWN = {"sku_barcode", "stock_movement", "price_alert", "board_game_info"}   # removed together with the SKU
_LABEL = {"sale_line": "ventas", "order_line": "pedidos", "trade_in_item": "compras", "stock_count_line": "conteos",
          "event": "eventos", "sale": "ventas"}


async def _sku_references(db: AsyncSession, sku_id: int) -> dict[str, int]:
    """Every table with a column pointing at sku.id (found from the schema, so new tables are covered)."""
    out = {}
    tables = [r[0] for r in (await db.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))).all()]
    for t in tables:
        if t in _OWN or t == "sku" or t.startswith("sqlite_") or t == "alembic_version":
            continue
        cols = [c[1] for c in (await db.execute(text(f'PRAGMA table_info("{t}")'))).all()]
        for col in cols:
            if col == "sku_id" or col.endswith("_sku_id"):
                n = (await db.execute(text(f'SELECT COUNT(*) FROM "{t}" WHERE "{col}" = :i'), {"i": sku_id})).scalar()
                if n:
                    out[t] = out.get(t, 0) + n
    return out


@router.delete("/admin/skus/{sku_id}", dependencies=[Depends(require_owner)])
async def delete_sku(sku_id: int, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    sku = await _get(db, sku_id)
    refs = await _sku_references(db, sku_id)
    if refs:
        used = ", ".join(sorted({_LABEL.get(t, t) for t in refs}))
        raise HTTPException(409, f"{sku.name} ya tiene historial ({used}). No se puede borrar; desactívalo para ocultarlo.")
    snapshot = {"code": sku.code, "name": sku.name, "category_id": sku.category_id, "quantity": sku.quantity,
                "shelf_price_cents": sku.shelf_price_cents, "cost_cents": sku.cost_cents}
    await db.execute(delete(SkuBarcode).where(SkuBarcode.sku_id == sku_id))
    await db.execute(delete(StockMovement).where(StockMovement.sku_id == sku_id))
    await db.execute(text("DELETE FROM price_alert WHERE sku_id = :i"), {"i": sku_id})
    await db.execute(text("DELETE FROM board_game_info WHERE sku_id = :i"), {"i": sku_id})
    await db.delete(sku)
    await log_action(db, "sku", sku_id, "delete", snapshot, actor=who)
    await db.commit()
    return {"deleted": sku_id, "code": snapshot["code"]}


# ---- product photos (shop, Taller) --------------------------------------------------------------
# Stored under data/product_images/ and served publicly (product pages are public); the SKU's
# image_url points at the public route. Upload is staff-only.
PRODUCT_IMAGE_MAX = 8 * 1024 * 1024


@router.post("/skus/{sku_id}/image")
async def upload_sku_image(sku_id: int, image: UploadFile = File(...), db: AsyncSession = Depends(get_db),
                           who: Actor = Depends(actor)):
    from app.config import settings
    from app.uploads import image_kind, new_name
    sku = await _get(db, sku_id)
    data = await image.read(PRODUCT_IMAGE_MAX + 1)
    if len(data) > PRODUCT_IMAGE_MAX:
        raise HTTPException(413, "la foto puede pesar hasta 8 MB")
    ext = image_kind(data[:16])
    if ext is None:
        raise HTTPException(415, "la foto debe ser JPG, PNG o WebP")
    folder = settings.data_dir / "product_images"
    folder.mkdir(parents=True, exist_ok=True)
    name = new_name(ext)
    (folder / name).write_bytes(data)
    old = sku.image_url
    sku.image_url = f"/api/v1/public/shop/images/{name}"
    await log_action(db, "sku", sku.id, "image", {"old": old, "new": sku.image_url}, actor=who)
    await db.commit()
    return (await svc.describe(db, [sku]))[0]


# ---- board game details (Juegos de mesa filters) -------------------------------------------------

class BoardGameIn(BaseModel):
    language: str | None = Field(None, pattern="^(es|en|es_en|multi)$")
    min_players: int | None = Field(None, ge=1, le=100)
    max_players: int | None = Field(None, ge=1, le=100)
    min_minutes: int | None = Field(None, ge=1, le=1440)
    max_minutes: int | None = Field(None, ge=1, le=1440)
    level: str | None = Field(None, pattern="^(ligero|medio|pesado|exigente)$")
    min_age: int | None = Field(None, ge=0, le=99)
    game_type: str | None = Field(None, pattern="^(base|expansion|edicion_especial)$")
    mechanics: list[str] = []
    themes: list[str] = []
    occasions: list[str] = []
    publisher: str | None = Field(None, max_length=120)
    compare_at_cents: int | None = Field(None, ge=0)


@router.get("/skus/{sku_id}/board-game")
async def get_board_game(sku_id: int, db: AsyncSession = Depends(get_db)):
    from app.models.sku import BoardGameInfo
    from app.services import board_games
    await _get(db, sku_id)
    return board_games.info_dict(await db.get(BoardGameInfo, sku_id))


@router.put("/skus/{sku_id}/board-game")
async def put_board_game(sku_id: int, body: BoardGameIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    import json
    from app.models.sku import BoardGameInfo
    from app.services import board_games as bg
    sku = await _get(db, sku_id)
    if sku.category_id != "board_game":
        raise HTTPException(422, "solo los juegos de mesa llevan ficha")
    if body.min_players and body.max_players and body.max_players < body.min_players:
        raise HTTPException(422, "el máximo de jugadores es menor que el mínimo")
    if body.min_minutes and body.max_minutes and body.max_minutes < body.min_minutes:
        raise HTTPException(422, "la duración máxima es menor que la mínima")
    for vals, allowed, what in ((body.mechanics, set(bg.MECHANICS), "mecánica"), (body.themes, set(bg.THEMES), "temática"),
                                (body.occasions, set(bg.TAGGED_OCCASIONS), "ocasión")):
        if set(vals) - allowed:
            raise HTTPException(422, f"{what} no válida: {', '.join(sorted(set(vals) - allowed))}")
    row = await db.get(BoardGameInfo, sku_id) or BoardGameInfo(sku_id=sku_id)
    data = body.model_dump()
    for k in ("mechanics", "themes", "occasions"):
        data[k] = json.dumps(sorted(set(data[k])), ensure_ascii=False)
    data["publisher"] = (data["publisher"] or "").strip() or None
    for k, v in data.items():
        setattr(row, k, v)
    db.add(row)
    await log_action(db, "sku", sku_id, "board_game", body.model_dump(), actor=who)
    await db.commit()
    return bg.info_dict(row)
