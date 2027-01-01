"""Online shop (public). Lists SKUs flagged for online sale; `id` is the SKU
id, prices are MXN amounts (shelf price, IVA included)."""
import json
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.games import enabled_game_ids
from app.catalog import popularity
from app.catalog.query import compile_query
from app.catalog.slugs import URL_TO_FINISH
from app.catalog.treatments import split_name
from app.database import get_db
from app.models.card import Card, CardPopularity
from app.models.catalog import CatalogProduct
from app.models.catalog import CurrentPrice
from app.models.game import CardSet, Game
from app.models.sku import Sku, SkuCategory
from app.services.skus import FOIL_FINISHES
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
        "id": s.id, "kind": "card", "card_id": c.id, "slug": c.slug, "name": c.name_en, "image_url": c.img_small,
        "rarity": c.rarity, "set_id": c.set_id, "condition": s.condition, "language": s.language,
        "is_foil": s.finish in FOIL_FINISHES, "finish": s.finish, "price": float(from_cents(s.shelf_price_cents)),
        "price_cents": s.shelf_price_cents, "available": _available(s), "game_id": s.game_id,
    }


def _product_item(s: Sku, images: dict) -> dict:
    return {
        "id": s.id, "kind": "product", "slug": s.slug, "name": s.name, "game_id": s.game_id, "product_type": s.category_id,
        "image_url": (s.image_url if s.image_url and not s.image_url.startswith("http") else None)
                     or images.get(s.catalog_product_id) or s.image_url, "language": s.language,
        "price": float(from_cents(s.shelf_price_cents)), "price_cents": s.shelf_price_cents,
        "available": _available(s), "description": s.notes,
        "made_to_order": s.made_to_order, "lead_time_days": s.lead_time_days,
    }


async def _images(db, skus) -> dict:
    ids = [s.catalog_product_id for s in skus if s.catalog_product_id]
    if not ids:
        return {}
    return dict((await db.execute(select(CatalogProduct.id, func.coalesce(CatalogProduct.local_image, CatalogProduct.image_url))
                                  .where(CatalogProduct.id.in_(ids)))).all())


TAG_RE = re.compile(r"^[a-z0-9_]{1,40}$")


def _by_condition(copies: list[Sku]) -> list[dict]:
    """Per condition, the cheapest copy (what «Agregar» adds) and the units available, best condition first."""
    out = []
    for cond in CONDITIONS:
        mine = [x for x in copies if x.condition == cond]
        if mine:
            best = min(mine, key=lambda x: x.shelf_price_cents)
            out.append({"sku_id": best.id, "condition": cond, "language": best.language,
                        "price": float(from_cents(best.shelf_price_cents)), "price_cents": best.shelf_price_cents,
                        "available": sum(_available(x) for x in mine)})
    return out


async def _variant_tiles(db, enabled, keys: list[tuple[str, str]]) -> list[dict]:
    """Shop tiles for (card, finish) variants, in the given order: cheapest copy, a price per condition, total
    available (E11 R1.3). Variants with no copy online are dropped."""
    if not keys:
        return []
    cards = {c.id: c for c in (await db.execute(select(Card).where(Card.id.in_({k[0] for k in keys})))).scalars()}
    skus = (await db.execute(select(Sku).where(Sku.card_id.in_(list(cards)), Sku.category_id == "single", *_online(enabled))
                             .order_by(Sku.shelf_price_cents))).scalars().all()
    sets = {cs.id: cs for cs in (await db.execute(select(CardSet).where(
        CardSet.id.in_({c.set_id for c in cards.values()})))).scalars()} if cards else {}
    by_key: dict[tuple, list[Sku]] = {}
    for s_ in skus:
        by_key.setdefault((s_.card_id, s_.finish), []).append(s_)
    items = []
    for key in keys:
        copies = by_key.get(key, [])
        if not copies or key[0] not in cards:
            continue
        c = cards[key[0]]
        cs = sets.get(c.set_id)
        items.append({**_card_item(copies[0], c), "available": sum(_available(x) for x in copies), "base_name": _base_name(c),
                      "treatment": c.treatment, "set_code": cs.code if cs else None, "set_name": cs.name if cs else None,
                      "conditions": [k for k in CONDITIONS if any(x.condition == k for x in copies)],
                      "by_condition": _by_condition(copies),
                      "several_prices": len({x.shelf_price_cents for x in copies}) > 1})
    return items


@router.get("/cards")
async def browse_cards(q: str | None = None, game: str | None = None, sort: str = "name", treatment: str | None = None,
                       page: int = Query(1, ge=1), per_page: int = Query(24, ge=1, le=48),
                       db: AsyncSession = Depends(get_db)):
    """Singles in stock, one item per variant (card + finish; E11 R1.3): the cheapest copy's price, all conditions,
    the total available. `treatment` filters by tag (showcase, alternate_art…); `treatments` lists the tags of the
    matching variants for the filter."""
    enabled = await enabled_game_ids(db)
    avail = func.max(0, func.min(Sku.online_quantity, Sku.quantity - Sku.reserved_quantity))
    where = [Sku.category_id == "single", *_online(enabled)]
    cond, unknown = compile_query(q or "", game)      # E13: Scryfall-style syntax; plain words = name
    if cond is not None:
        where.append(cond)
    if game:
        where.append(Sku.game_id == game)
    facets: dict[str, list] = {}
    base = select(Sku.card_id, Sku.finish, func.min(Sku.shelf_price_cents).label("price"),
                  func.sum(avail).label("available"), func.max(Sku.created_at).label("created"),
                  Card.name_en.label("name"), Card.treatment_tags.label("tags")) \
        .join(Card, Card.id == Sku.card_id).where(*where).group_by(Sku.card_id, Sku.finish)
    sub = base.subquery()
    for tags_json, n in (await db.execute(select(sub.c.tags, func.count()).where(sub.c.tags.is_not(None))
                                          .group_by(sub.c.tags))).all():
        for t in json.loads(tags_json):
            facets.setdefault(t, [0])[0] += n
    if treatment and TAG_RE.match(treatment):
        base = base.where(Card.treatment_tags.like(f'%"{treatment}"%'))
        sub = base.subquery()
    total = (await db.execute(select(func.count()).select_from(sub))).scalar_one()
    sel = select(sub)
    if sort == "popular":                                   # E4 R12
        sel = sel.outerjoin(CardPopularity, CardPopularity.card_id == sub.c.card_id)
        order = func.coalesce(CardPopularity.score, 0).desc()
    else:
        order = {"new": sub.c.created.desc(), "price_asc": sub.c.price.asc(), "price_desc": sub.c.price.desc()}.get(sort, sub.c.name)
    groups = (await db.execute(sel.order_by(order, sub.c.name, sub.c.card_id, sub.c.finish)
                               .offset((page - 1) * per_page).limit(per_page))).all()
    items = await _variant_tiles(db, enabled, [(g.card_id, g.finish) for g in groups])
    return {"items": items, "total": total, "page": page, "unknown": unknown,
            **({"popular_note": await popularity.note(db, game)} if sort == "popular" else {}),
            "treatments": sorted(({"tag": t, "count": n[0]} for t, n in facets.items()), key=lambda x: -x["count"])[:15]}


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


@router.get("/products/by-slug")
async def product_by_slug(slug: str, db: AsyncSession = Depends(get_db)):
    """E13 R4: /producto/<slug>."""
    sid = (await db.execute(select(Sku.id).where(Sku.slug == slug[:220].strip("/")))).scalar()
    if sid is None:
        raise HTTPException(404, "producto no encontrado")
    return await product_detail(sid, db)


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

    # newest arrivals: one tile per card + finish (conditions inside), like the catalog (E11)
    newest = (await db.execute(select(Sku).where(*online).order_by(Sku.created_at.desc(), Sku.id.desc())
                               .limit(120))).scalars().all()
    picks: list[tuple[str, object]] = []
    seen: set = set()
    for s_ in newest:
        if s_.category_id == "single" and s_.card_id:
            key = ("card", (s_.card_id, s_.finish))
        elif s_.category_id in SHOP_CATEGORIES:
            key = ("product", s_.id)
        else:
            continue
        if key not in seen:
            seen.add(key)
            picks.append((key[0], key[1] if key[0] == "card" else s_))
        if len(picks) == 12:
            break
    tiles = {(t["card_id"], t["finish"]): t for t in await _variant_tiles(db, enabled, [k for kind, k in picks if kind == "card"])}
    images = await _images(db, [x for kind, x in picks if kind == "product"])
    arrivals = [tiles[x] if kind == "card" else _product_item(x, images) for kind, x in picks if kind == "product" or x in tiles]

    from datetime import datetime, timedelta
    now = datetime.utcnow()
    events = (await db.execute(select(Event).where(
        Event.status == "scheduled", Event.visibility == "public", Event.ends_at >= now,
        Event.starts_at < now + timedelta(days=21), (Event.game_id.is_(None)) | Event.game_id.in_(enabled))
        .order_by(Event.starts_at).limit(6))).scalars().all()
    store = {k: await get_setting(db, f"store_{k}") for k in
             ("display_name", "tagline", "address", "hours", "phone", "whatsapp", "instagram", "maps_url")}
    from app.catalog import newest_sets
    return {
        "newest_sets": await newest_sets.cached(db),                 # E16: the TCG menu's newest sets per game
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


OTHER_PRINTINGS_SOLD_OUT_MAX = 60   # MTG basic lands have hundreds of printings: list every one in stock, cap the rest


def _icon_url(cs: CardSet | None) -> str | None:
    return f"/api/v1/public/catalog/set-icons/{cs.icon_path}.svg" if cs is not None and cs.icon_path else None


def _set_info(cs: CardSet | None, set_id: str) -> dict:
    return {"id": set_id, "name": cs.name if cs else set_id, "code": cs.code if cs else None, "icon_url": _icon_url(cs),
            "slug": cs.slug if cs else None}


def _base_name(card: Card) -> str:
    return card.name_en if card.game_id == "mtg" else split_name(card.game_id, card.name_en)[0]


async def _market_by_card(db, cards: list[Card], rate) -> dict[str, dict[str, int]]:
    """{card_id: {finish: market price in MXN cents}} from the effective (picked) prices."""
    ids = [c.id for c in cards]
    rows: dict[str, list] = {}
    for i in range(0, len(ids), 500):
        for p in (await db.execute(select(CurrentPrice).where(CurrentPrice.subject_type == "card",
                                                              CurrentPrice.subject_id.in_(ids[i:i + 500])))).scalars():
            rows.setdefault(p.subject_id, []).append(p)
    game = {c.id: c.game_id for c in cards}
    return {cid: {e.finish: apply_rate(e.usd_cents, rate) for e in pick(rs, game[cid] == "mtg")} for cid, rs in rows.items()}


@router.get("/card")
async def card_detail(request: Request, id: str | None = None, slug: str | None = None, finish: str | None = None,
                      db: AsyncSession = Depends(get_db)):
    """One card for the shop's detail page (E11 R1, R4): every copy we sell online by condition and finish, the
    finish shown (`finish`, default the cheapest in stock), the card's finishes with price and stock, and every
    other printing of the same card (same print group), in stock first, then cheapest first."""
    if slug:
        card = (await db.execute(select(Card).where(Card.slug == slug[:220].strip("/")))).scalar_one_or_none()
        finish = URL_TO_FINISH(finish) if finish else None
    else:
        card = await db.get(Card, id) if id else None
    enabled = await enabled_game_ids(db)
    if card is None or card.game_id not in enabled:
        raise HTTPException(404, "card not found")
    id = card.id
    card_set = await db.get(CardSet, card.set_id)
    skus = (await db.execute(select(Sku).where(Sku.card_id == id, *_online(enabled))
                             .order_by(Sku.shelf_price_cents.desc()))).scalars().all()
    rows = (await db.execute(select(CurrentPrice).where(CurrentPrice.subject_type == "card",
                                                         CurrentPrice.subject_id == id))).scalars().all()
    rate = await get_setting(db, "usd_to_mxn")
    market = {}
    for eff in pick(rows, card.game_id == "mtg"):
        market[eff.finish] = {"mxn": float(from_cents(apply_rate(eff.usd_cents, rate))), "basis": eff.basis,
                              "source": eff.source, "stale": eff.stale}
    finishes = sorted({s.finish for s in skus} | set(market) | ({"normal"} if not market and not skus else set()),
                      key=lambda f: (f != "normal", f))
    conditions = []
    from app.catalog.conditions import MARKS
    for cond in CONDITIONS:
        offers, marked = {}, {}
        for f in finishes:
            copies = [s for s in skus if s.condition == cond and s.finish == f and not s.marks]
            if copies:
                best = min(copies, key=lambda s: s.shelf_price_cents)
                offers[f] = {**_card_item(best, card), "languages": sorted({s.language for s in copies}),
                             "available": sum(_available(s) for s in copies)}
            # E15: signed / altered copies are separate rows, graded by physical condition
            for s_ in (s for s in skus if s.condition == cond and s.finish == f and s.marks):
                marked.setdefault(f, []).append({**_card_item(s_, card), "languages": [s_.language],
                                                 "marks": [MARKS[m] for m in s_.marks.split(",") if m in MARKS]})
        conditions.append({"condition": cond, "label": CONDITION_LABEL[cond], "offers": offers, "marked": marked})

    options = []
    for f in finishes:
        copies = [s for s in skus if s.finish == f]
        stock = sum(_available(s) for s in copies)
        cheapest = min((s.shelf_price_cents for s in copies), default=None)
        options.append({"finish": f, "available": stock, "sold_out": stock == 0,
                        "price": float(from_cents(cheapest)) if cheapest is not None else None,
                        "market_mxn": market[f]["mxn"] if f in market else None})
    in_stock_opts = [o for o in options if not o["sold_out"]]
    chosen = finish if finish in finishes else (
        min(in_stock_opts, key=lambda o: o["price"])["finish"] if in_stock_opts else finishes[0])

    others, total, available = await _other_printings(db, card, enabled, rate)
    await popularity.count_view(db, card.id, request.headers.get("user-agent"))     # E4 R12 signal (b)
    await db.commit()
    return {
        "card": {"id": card.id, "slug": card.slug, "name": card.name_en, "base_name": _base_name(card), "game_id": card.game_id,
                 "rarity": card.rarity, "card_type": card.card_type, "collector_number": card.collector_number,
                 "treatment": card.treatment, "set": _set_info(card_set, card.set_id),
                 "image_url": card.img_large},
        "finish": chosen,
        "finishes": finishes,
        "finish_options": options,
        "market": market,
        "conditions": conditions,
        "in_stock": sum(_available(s) for s in skus),
        "other_printings": others,
        "other_counts": {"available": available, "total": total},
    }


async def _other_printings(db, card: Card, enabled, rate) -> tuple[list[dict], int, int]:
    """Every (printing, finish) of the card's print group except this card. Price: ours (cheapest online copy)
    when in stock, else the market reference in pesos (`price_kind`)."""
    if not card.print_group:
        return [], 0, 0
    cards = (await db.execute(select(Card).where(Card.game_id == card.game_id, Card.print_group == card.print_group,
                                                 Card.id != card.id, Card.delisted_at.is_(None)))).scalars().all()
    if not cards:
        return [], 0, 0
    ids = [c.id for c in cards]
    stock: dict[tuple[str, str], list[Sku]] = {}
    for i in range(0, len(ids), 500):
        for s in (await db.execute(select(Sku).where(Sku.card_id.in_(ids[i:i + 500]), *_online(enabled)))).scalars():
            stock.setdefault((s.card_id, s.finish), []).append(s)
    market = await _market_by_card(db, cards, rate)
    sets = {cs.id: cs for cs in (await db.execute(select(CardSet).where(
        CardSet.id.in_({c.set_id for c in cards})))).scalars()}
    items = []
    for c in cards:
        fins = set(market.get(c.id, {})) | {f for (cid, f) in stock if cid == c.id}
        for f in sorted(fins or {"normal"}, key=lambda f: (f != "normal", f)):
            copies = stock.get((c.id, f), [])
            avail = sum(_available(s) for s in copies)
            ours = min((s.shelf_price_cents for s in copies), default=None)
            ref = market.get(c.id, {}).get(f)
            cents = ours if ours is not None else ref
            items.append({"card_id": c.id, "slug": c.slug, "finish": f, "name": c.name_en, "base_name": _base_name(c),
                          "collector_number": c.collector_number, "treatment": c.treatment,
                          "set": _set_info(sets.get(c.set_id), c.set_id), "image_url": c.img_small,
                          "available": avail, "price": float(from_cents(cents)) if cents is not None else None,
                          "price_kind": "ours" if ours is not None else ("market" if ref is not None else None)})
    items.sort(key=lambda x: (x["available"] == 0, x["price"] is None, x["price"] or 0, x["set"]["name"], x["collector_number"]))
    available = sum(1 for x in items if x["available"])
    shown = [x for x in items if x["available"]] + [x for x in items if not x["available"]][:OTHER_PRINTINGS_SOLD_OUT_MAX]
    return shown, len(items), available
