"""Online shop (public). Lists SKUs flagged for online sale; `id` is the SKU
id, prices are MXN amounts (shelf price, IVA included)."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.games import enabled_game_ids
from app.database import get_db
from app.models.card import Card
from app.models.catalog import CatalogProduct
from app.models.catalog import CurrentPrice
from app.models.game import CardSet, Game
from app.models.sku import Sku, SkuCategory
from app.models.event import Event
from app.money import apply_rate, from_cents
from app.pricing.effective import pick
from app.settings_registry import get_setting

router = APIRouter(prefix="/api/v1/public/shop", tags=["shop"])

# Game order on the shop: the store's main game first, then by name.
GAME_ORDER = ["riftbound", "mtg", "pokemon", "onepiece", "lorcana", "yugioh", "swu", "fab"]
# Categories customers can browse (drinks, food and services are POS-only).
SHOP_CATEGORIES = ("sealed", "board_game", "accessory", "hobby", "printed_3d")
SORTS = {"name", "new", "price_asc", "price_desc"}


def _available(s: Sku) -> int:
    return max(0, min(s.online_quantity, s.quantity - s.reserved_quantity))


def _online(enabled):
    return (Sku.available_online.is_(True), Sku.active.is_(True), Sku.online_quantity > 0,
            Sku.quantity > Sku.reserved_quantity, Sku.shelf_price_cents.is_not(None),
            (Sku.game_id.is_(None)) | Sku.game_id.in_(enabled))


def _order(sort: str, name_col):
    return {"new": Sku.created_at.desc(), "price_asc": Sku.shelf_price_cents.asc(),
            "price_desc": Sku.shelf_price_cents.desc()}.get(sort, name_col)


def _card_item(s: Sku, c: Card) -> dict:
    return {
        "id": s.id, "kind": "card", "card_id": c.id, "name": c.name_en, "image_url": c.image_url_small,
        "rarity": c.rarity, "set_id": c.set_id, "condition": s.condition, "language": s.language,
        "is_foil": s.finish == "foil", "finish": s.finish, "price": float(from_cents(s.shelf_price_cents)),
        "price_cents": s.shelf_price_cents, "available": _available(s), "game_id": s.game_id,
    }


def _product_item(s: Sku, images: dict) -> dict:
    return {
        "id": s.id, "kind": "product", "name": s.name, "game_id": s.game_id, "product_type": s.category_id,
        "image_url": s.image_url or images.get(s.catalog_product_id), "language": s.language,
        "price": float(from_cents(s.shelf_price_cents)), "price_cents": s.shelf_price_cents,
        "available": _available(s), "description": s.notes,
        "made_to_order": s.made_to_order, "lead_time_days": s.lead_time_days,
    }


async def _images(db, skus) -> dict:
    ids = [s.catalog_product_id for s in skus if s.catalog_product_id]
    if not ids:
        return {}
    return dict((await db.execute(select(CatalogProduct.id, CatalogProduct.image_url)
                                  .where(CatalogProduct.id.in_(ids)))).all())


@router.get("/cards")
async def browse_cards(q: str | None = None, game: str | None = None, sort: str = "name",
                       page: int = Query(1, ge=1), per_page: int = Query(24, ge=1, le=48),
                       db: AsyncSession = Depends(get_db)):
    enabled = await enabled_game_ids(db)
    query = select(Sku, Card).join(Card, Card.id == Sku.card_id).where(Sku.category_id == "single", *_online(enabled))
    if q:
        for word in q.split():
            query = query.where(Card.name_en.ilike(f"%{word}%"))
    if game:
        query = query.where(Sku.game_id == game)
    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    rows = (await db.execute(query.order_by(_order(sort, Card.name_en))
                             .offset((page - 1) * per_page).limit(per_page))).all()
    return {"items": [_card_item(s, c) for s, c in rows], "total": total, "page": page}


@router.get("/products")
async def browse_products(q: str | None = None, game: str | None = None, category: str | None = None,
                          sort: str = "name", page: int = Query(1, ge=1), per_page: int = Query(24, ge=1, le=48),
                          db: AsyncSession = Depends(get_db)):
    enabled = await enabled_game_ids(db)
    query = select(Sku).where(Sku.category_id.in_(SHOP_CATEGORIES), *_online(enabled))
    if q:
        for word in q.split():
            query = query.where(Sku.name.ilike(f"%{word}%"))
    if game:
        query = query.where(Sku.game_id == game)
    if category:   # one category or a comma list (header folders: accessory,hobby,printed_3d)
        query = query.where(Sku.category_id.in_([c for c in category.split(",") if c]))
    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    skus = (await db.execute(query.order_by(_order(sort, Sku.name))
                             .offset((page - 1) * per_page).limit(per_page))).scalars().all()
    images = await _images(db, skus)
    return {"items": [_product_item(s, images) for s in skus], "total": total, "page": page}


@router.get("/products/{sku_id}")
async def product_detail(sku_id: int, db: AsyncSession = Depends(get_db)):
    """A sealed product, board game or accessory page (cards have /card). Out-of-stock items still show, as agotado."""
    s = await db.get(Sku, sku_id)
    enabled = await enabled_game_ids(db)
    if (s is None or s.category_id not in SHOP_CATEGORIES or not s.active or not s.available_online
            or s.shelf_price_cents is None or (s.game_id and s.game_id not in enabled)):
        raise HTTPException(404, "producto no encontrado")
    item = _product_item(s, await _images(db, [s]))
    return item


@router.get("/images/{name}")
async def product_image(name: str):
    """Product photos uploaded by staff (public, like the product pages they belong to)."""
    from fastapi.responses import FileResponse
    from app.config import settings
    from app.uploads import MEDIA, NAME
    path = settings.data_dir / "product_images" / name
    if not NAME.match(name) or not path.is_file():
        raise HTTPException(404, "imagen no encontrada")
    return FileResponse(path, media_type=MEDIA[name.rsplit(".", 1)[1]],
                        headers={"Cache-Control": "public, max-age=31536000, immutable", "X-Content-Type-Options": "nosniff"})


@router.get("/board-games/options")
async def board_game_options():
    from app.services import board_games
    return board_games.options()


@router.get("/board-games")
async def board_games_catalog(q: str | None = None, sort: str = "name", page: int = Query(1, ge=1),
                              per_page: int = Query(24, ge=1, le=48), stock: bool = False,
                              idioma: str | None = None, jugadores: str | None = None, duracion: str | None = None,
                              nivel: str | None = None, edad: str | None = None, precio: str | None = None,
                              tipo: str | None = None, oferta: str | None = None, mecanica: str | None = None,
                              tematica: str | None = None, editorial: str | None = None, ocasion: str | None = None,
                              db: AsyncSession = Depends(get_db)):
    """Juegos de mesa with the competitor's filter groups and live counts. Comma-separated values; out-of-stock
    games are listed (as agotado) unless `stock` is set."""
    from app.models.sku import BoardGameInfo
    from app.services import board_games as bg
    rows = (await db.execute(select(Sku, BoardGameInfo).outerjoin(BoardGameInfo, BoardGameInfo.sku_id == Sku.id).where(
        Sku.category_id == "board_game", Sku.active.is_(True), Sku.available_online.is_(True), Sku.shelf_price_cents.is_not(None)))).all()
    images = await _images(db, [s for s, _ in rows])
    items = []
    for s, info in rows:
        it = _product_item(s, images)
        it["info"] = bg.info_dict(info)
        items.append(it)
    if q:
        words = q.lower().split()
        items = [i for i in items if all(w in (i["name"] + " " + (i["info"]["publisher"] or "")).lower() for w in words)]
    raw = {"idioma": idioma, "jugadores": jugadores, "duracion": duracion, "nivel": nivel, "edad": edad, "precio": precio,
           "tipo": tipo, "oferta": oferta, "mecanica": mecanica, "tematica": tematica, "editorial": editorial, "ocasion": ocasion}
    selected = {k: [x for x in v.split(",") if x] for k, v in raw.items() if v}
    if stock:
        selected["stock"] = ["si"]
    shown, facets = bg.apply(items, selected)
    key = {"price_asc": lambda i: i["price_cents"], "price_desc": lambda i: -i["price_cents"],
           "new": lambda i: -i["id"]}.get(sort, lambda i: i["name"].lower())
    shown.sort(key=key)
    start = (page - 1) * per_page
    return {"items": shown[start:start + per_page], "total": len(shown), "page": page, "facets": facets}


@router.get("/legal")
async def legal_texts(db: AsyncSession = Depends(get_db)):
    """Aviso de privacidad, términos del programa de puntos y política de apartados (owner-editable settings)."""
    from app.settings_registry import get_setting
    return {"privacy": await get_setting(db, "privacy_notice_text"), "terms": await get_setting(db, "loyalty_terms_text"),
            "pickup": await get_setting(db, "pickup_policy_text"), "terms_version": await get_setting(db, "loyalty_terms_version")}


@router.get("/home")
async def home(db: AsyncSession = Depends(get_db)):
    """Everything the shop's front page needs in one call: games with what's in
    stock for each, browsable categories, newest arrivals, open tournaments
    and the store's contact details."""
    enabled = await enabled_game_ids(db)
    online = _online(enabled)
    games = {g.id: g for g in (await db.execute(select(Game).where(Game.id.in_(enabled)))).scalars()}
    counts = (await db.execute(select(Sku.game_id, Sku.category_id, func.count())
                               .where(*online).group_by(Sku.game_id, Sku.category_id))).all()
    per_game: dict[str, dict] = {}
    per_cat: dict[str, int] = {}
    for game_id, cat, n in counts:
        if game_id:
            g = per_game.setdefault(game_id, {"singles": 0, "products": 0})
            g["singles" if cat == "single" else "products"] += n
        per_cat[cat] = per_cat.get(cat, 0) + n
    order = {g: i for i, g in enumerate(GAME_ORDER)}
    game_list = [{"id": g.id, "name": g.name, **per_game.get(g.id, {"singles": 0, "products": 0})}
                 for g in sorted(games.values(), key=lambda g: (order.get(g.id, 99), g.name))]

    cats = {c.id: c for c in (await db.execute(select(SkuCategory))).scalars()}
    categories = [{"id": cid, "name": cats[cid].name if cid in cats else cid, "count": per_cat.get(cid, 0)}
                  for cid in ("single", *SHOP_CATEGORIES)]

    newest = (await db.execute(select(Sku).where(*online).order_by(Sku.created_at.desc(), Sku.id.desc())
                               .limit(12))).scalars().all()
    cards = {c.id: c for c in (await db.execute(select(Card).where(
        Card.id.in_([s.card_id for s in newest if s.card_id])))).scalars()}
    images = await _images(db, newest)
    arrivals = [(_card_item(s, cards[s.card_id]) if s.card_id in cards else _product_item(s, images)) for s in newest
                if (s.category_id == "single" and s.card_id in cards) or s.category_id in SHOP_CATEGORIES]

    from datetime import datetime, timedelta
    now = datetime.utcnow()
    events = (await db.execute(select(Event).where(
        Event.status == "scheduled", Event.visibility == "public", Event.ends_at >= now,
        Event.starts_at < now + timedelta(days=21), (Event.game_id.is_(None)) | Event.game_id.in_(enabled))
        .order_by(Event.starts_at).limit(6))).scalars().all()
    store = {k: await get_setting(db, f"store_{k}") for k in
             ("display_name", "tagline", "address", "hours", "phone", "whatsapp", "instagram", "maps_url")}
    return {
        "games": game_list,
        "categories": categories,
        "new_arrivals": arrivals,
        "events": [{"id": e.id, "name": e.title, "game_id": e.game_id, "format": e.format, "status": e.status, "kind": e.kind,
                    "max_players": e.capacity, "entry_fee_cents": e.entry_fee_cents,
                    "starts_at": e.starts_at.isoformat()} for e in events],
        "store": store,
    }


CONDITIONS = ("NM", "LP", "MP", "HP", "DMG")
CONDITION_LABEL = {"NM": "Near Mint", "LP": "Lightly Played", "MP": "Moderately Played",
                   "HP": "Heavily Played", "DMG": "Damaged"}


@router.get("/card")
async def card_detail(id: str, db: AsyncSession = Depends(get_db)):
    """One card for the shop's detail page: every copy we sell online, grouped
    by condition and finish, plus the market reference price per finish."""
    card = await db.get(Card, id)
    enabled = await enabled_game_ids(db)
    if card is None or card.game_id not in enabled:
        raise HTTPException(404, "card not found")
    card_set = await db.get(CardSet, card.set_id)
    skus = (await db.execute(select(Sku).where(Sku.card_id == id, *_online(enabled))
                             .order_by(Sku.shelf_price_cents.desc()))).scalars().all()
    finishes = sorted({s.finish for s in skus} | {"normal"}, key=lambda f: (f != "normal", f))
    rows = (await db.execute(select(CurrentPrice).where(CurrentPrice.subject_type == "card",
                                                         CurrentPrice.subject_id == id))).scalars().all()
    rate = await get_setting(db, "usd_to_mxn")
    market = {}
    for eff in pick(rows, card.game_id == "mtg"):
        market[eff.finish] = {"mxn": float(from_cents(apply_rate(eff.usd_cents, rate))), "basis": eff.basis,
                              "source": eff.source, "stale": eff.stale}
    finishes = sorted(set(finishes) | set(market), key=lambda f: (f != "normal", f))
    conditions = []
    for cond in CONDITIONS:
        offers = {}
        for f in finishes:
            copies = [s for s in skus if s.condition == cond and s.finish == f]
            if copies:
                best = min(copies, key=lambda s: s.shelf_price_cents)
                offers[f] = {**_card_item(best, card), "languages": sorted({s.language for s in copies}),
                             "available": sum(_available(s) for s in copies)}
        conditions.append({"condition": cond, "label": CONDITION_LABEL[cond], "offers": offers})
    return {
        "card": {"id": card.id, "name": card.name_en, "game_id": card.game_id, "rarity": card.rarity,
                 "card_type": card.card_type, "collector_number": card.collector_number,
                 "set": {"id": card.set_id, "name": card_set.name if card_set else card.set_id,
                         "code": card_set.code if card_set else None},
                 "image_url": card.image_url_large or card.image_url_normal or card.image_url_small},
        "finishes": finishes,
        "market": market,
        "conditions": conditions,
        "in_stock": sum(_available(s) for s in skus),
    }
