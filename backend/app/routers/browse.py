"""E13 tasks 2 (R1, R2, R2b): browse singles by URL — games, a game's sets, a set's cards — with English filters.

`/carta/<game>/<set>?in_stock=1` lists variants in stock; without `in_stock` the whole set, cards we don't have
greyed out (no price). Filters: finish, treatment, rarity, condition, price, q (search syntax), sort, page,
color (+color_mode=exact), cost, type. Unknown values are ignored."""
from __future__ import annotations

import difflib
import json
import re

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import Integer, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog import attributes
from app.catalog.games import enabled_game_ids
from app.catalog.query import _color_cond, compile_query
from app.database import get_db
from app.models.card import Card, CardPopularity
from app.models.game import CardSet, Game
from app.models.sku import Sku
from app.routers.shop import CONDITIONS, _base_name, _icon_url, _online, _variant_tiles
from app.services.skus import FINISHES

router = APIRouter(prefix="/api/v1/public/shop/browse", tags=["shop"])
PER_PAGE = 48
SORTS = ("number", "name", "price_asc", "price_desc", "popular", "new")


def _range(v: str | None) -> tuple[float | None, float | None] | None:
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)?\s*(-)?\s*(\d+(?:\.\d+)?)?\s*", v or "")
    if not v or not m or (m.group(1) is None and m.group(3) is None):
        return None
    lo = float(m.group(1)) if m.group(1) else None
    hi = float(m.group(3)) if m.group(3) else (None if m.group(2) else lo)
    return lo, hi


def _card_filters(game: str, color, color_mode, cost, type_, rarity, treatment, q) -> tuple[list, list[str]]:
    conds, unknown = [], []
    if color:
        vals = [c.strip() for c in color.split(",") if c.strip()]
        special = next((v for v in vals if v.lower() in ("colorless", "multicolor")), None)
        if special:
            conds.append(_color_cond(Card.colors, ":", special.lower(), None))
        elif vals:
            vals = [v.upper() for v in vals] if game == "mtg" else vals
            conds.append(_color_cond(Card.colors, "=" if color_mode == "exact" else ":", vals, None))
    if (r := _range(cost)) is not None:
        lo, hi = r
        if lo is not None:
            conds.append(Card.cost >= lo)
        if hi is not None:
            conds.append(Card.cost <= hi)
    if type_:
        conds.append(or_(*[Card.card_type.ilike(f"%{t.strip()}%") for t in type_.split(",") if t.strip()]))
    if rarity:
        conds.append(func.lower(Card.rarity).in_([r.strip().lower() for r in rarity.split(",") if r.strip()]))
    if treatment and re.fullmatch(r"[a-z0-9_]{1,40}", treatment):
        conds.append(Card.treatment_tags.like(f'%"{treatment}"%'))
    if q:
        c, unknown = compile_query(q, game)
        if c is not None:
            conds.append(c)
    return conds, unknown


def _sku_filters(finish, condition, price) -> list:
    conds = []
    if finish in FINISHES:
        conds.append(Sku.finish == finish)
    if condition and condition.upper() in CONDITIONS:
        conds.append(Sku.condition == condition.upper())
    if (r := _range(price)) is not None:
        lo, hi = r
        if lo is not None:
            conds.append(Sku.shelf_price_cents >= round(lo * 100))
        if hi is not None:
            conds.append(Sku.shelf_price_cents <= round(hi * 100))
    return conds


def _number_key():
    return cast(func.ltrim(Card.collector_number, "0"), Integer), Card.collector_number


async def _game_or_404(db, game: str, enabled) -> Game:
    g = await db.get(Game, game)
    if g is None or game not in enabled:
        names = list(enabled)
        raise HTTPException(404, {"not_found": "game", "suggestions": difflib.get_close_matches(game, names, 3, 0.3) or names[:5]})
    return g


@router.get("/games")
async def games(db: AsyncSession = Depends(get_db)):
    enabled = await enabled_game_ids(db)
    rows = (await db.execute(select(Sku.game_id, func.count(func.distinct(Sku.card_id + ":" + Sku.finish)))
                             .where(Sku.category_id == "single", *_online(enabled)).group_by(Sku.game_id))).all()
    names = dict((await db.execute(select(Game.id, Game.name).where(Game.id.in_(enabled)))).all())
    return [{"game_id": g, "name": names.get(g, g), "variants": n} for g, n in sorted(rows, key=lambda r: -r[1]) if g in names]


@router.get("/sets")
async def sets(game: str, db: AsyncSession = Depends(get_db)):
    enabled = await enabled_game_ids(db)
    g = await _game_or_404(db, game, enabled)
    rows = (await db.execute(
        select(CardSet, func.count(func.distinct(Sku.card_id + ":" + Sku.finish)))
        .join(Card, Card.set_id == CardSet.id).join(Sku, Sku.card_id == Card.id)
        .where(CardSet.game_id == game, Sku.category_id == "single", *_online(enabled)).group_by(CardSet.id)
        .order_by(func.coalesce(CardSet.released_at, CardSet.published_on).desc().nullslast(), CardSet.name))).all()
    popular = (await db.execute(
        select(Sku.card_id, Sku.finish).join(CardPopularity, CardPopularity.card_id == Sku.card_id)
        .where(Sku.game_id == game, Sku.category_id == "single", *_online(enabled), CardPopularity.score > 0)
        .group_by(Sku.card_id, Sku.finish).order_by(func.max(CardPopularity.score).desc()).limit(8))).all()
    return {"game": {"id": g.id, "name": g.name}, "attributes": attributes.for_game(game),
            "sets": [{"slug": s.slug, "code": s.code, "name": s.name, "released_at": s.released_at or s.published_on,
                      "icon_url": _icon_url(s), "variants": n} for s, n in rows],
            "popular": await _variant_tiles(db, enabled, [(c, f) for c, f in popular])}


@router.get("/cards")
async def cards(game: str, set: str, in_stock: int = 0, finish: str | None = None, treatment: str | None = None,
                rarity: str | None = None, condition: str | None = None, price: str | None = None, q: str | None = None,
                color: str | None = None, color_mode: str | None = None, cost: str | None = None, type: str | None = None,
                sort: str = "number", page: int = Query(1, ge=1, le=1000), db: AsyncSession = Depends(get_db)):
    enabled = await enabled_game_ids(db)
    g = await _game_or_404(db, game, enabled)
    cs = (await db.execute(select(CardSet).where(CardSet.slug == f"{game}/{set}".lower()))).scalar_one_or_none()
    if cs is None:
        all_sets = (await db.execute(select(CardSet.slug, CardSet.name).where(CardSet.game_id == game, CardSet.slug.is_not(None)))).all()
        by_key = {s.split("/", 1)[1]: (s, n) for s, n in all_sets}
        close = difflib.get_close_matches(set.lower(), list(by_key), 5, 0.5)
        close += [k for k, (_, n) in by_key.items() if set.lower() in n.lower() and k not in close][:5 - len(close)]
        raise HTTPException(404, {"not_found": "set", "suggestions": [{"slug": by_key[k][0], "name": by_key[k][1]} for k in close]})
    sort = sort if sort in SORTS else "number"
    card_conds, unknown = _card_filters(game, color, color_mode, cost, type, rarity, treatment, q)
    sku_conds = _sku_filters(finish, condition, price)
    base_cards = [Card.set_id == cs.id, Card.delisted_at.is_(None)]
    stock = select(Sku.card_id, Sku.finish, func.min(Sku.shelf_price_cents).label("price"), func.max(Sku.created_at).label("created")) \
        .join(Card, Card.id == Sku.card_id) \
        .where(Sku.category_id == "single", *_online(enabled), *base_cards, *card_conds, *sku_conds) \
        .group_by(Sku.card_id, Sku.finish).subquery()
    if in_stock:
        q_rows = select(stock.c.card_id, stock.c.finish).join(Card, Card.id == stock.c.card_id)
        order = {"name": [Card.name_en], "price_asc": [stock.c.price], "price_desc": [stock.c.price.desc()],
                 "new": [stock.c.created.desc()], "popular": [func.coalesce(CardPopularity.score, 0).desc()]}.get(sort, list(_number_key()))
        if sort == "popular":
            q_rows = q_rows.outerjoin(CardPopularity, CardPopularity.card_id == stock.c.card_id)
        total = (await db.execute(select(func.count()).select_from(stock))).scalar()
        keys = (await db.execute(q_rows.order_by(*order, Card.id, stock.c.finish != "normal", stock.c.finish)
                                 .offset((page - 1) * PER_PAGE).limit(PER_PAGE))).all()
        items = await _variant_tiles(db, enabled, [(c, f) for c, f in keys])
    else:
        # whole set: every card (filtered), each with its in-stock variants or one greyed tile
        cq = select(Card).where(*base_cards, *card_conds)
        if sku_conds:     # a stock-only filter (finish/condition/price) narrows to cards that have such copies
            cq = cq.where(Card.id.in_(select(stock.c.card_id)))
        total = (await db.execute(select(func.count()).select_from(cq.subquery()))).scalar()
        if sort == "popular":
            cq = cq.outerjoin(CardPopularity, CardPopularity.card_id == Card.id).order_by(func.coalesce(CardPopularity.score, 0).desc(), *_number_key())
        elif sort == "name":
            cq = cq.order_by(Card.name_en)
        else:
            cq = cq.order_by(*_number_key())
        page_cards = (await db.execute(cq.offset((page - 1) * PER_PAGE).limit(PER_PAGE))).scalars().all()
        ids = [c.id for c in page_cards]
        have = (await db.execute(select(stock.c.card_id, stock.c.finish).where(stock.c.card_id.in_(ids)))).all() if ids else []
        tiles = {(t["card_id"], t["finish"]): t for t in await _variant_tiles(db, enabled, [(c, f) for c, f in have])}
        items = []
        for c in page_cards:
            mine = [t for (cid, _), t in tiles.items() if cid == c.id]
            items += sorted(mine, key=lambda t: t["finish"] != "normal") or [_greyed(c, cs)]
    return {"game": {"id": g.id, "name": g.name}, "set": {"slug": cs.slug, "code": cs.code, "name": cs.name, "icon_url": _icon_url(cs),
                                                          "released_at": cs.released_at or cs.published_on},
            "in_stock": bool(in_stock), "total": total, "page": page, "per_page": PER_PAGE, "items": items, "unknown": unknown,
            "attributes": attributes.for_game(game), "facets": await _facets(db, enabled, cs.id, bool(in_stock))}


def _greyed(c: Card, cs: CardSet) -> dict:
    return {"id": None, "kind": "card", "card_id": c.id, "slug": c.slug, "name": c.name_en, "base_name": _base_name(c),
            "image_url": c.img_small, "rarity": c.rarity, "set_id": c.set_id, "set_code": cs.code, "set_name": cs.name,
            "treatment": c.treatment, "finish": "normal", "is_foil": False, "available": 0, "price": None, "price_cents": None,
            "conditions": [], "by_condition": [], "game_id": c.game_id, "sold_out": True}


async def _facets(db, enabled, set_id: str, in_stock: bool) -> dict:
    """Values that exist in this set (or its stock), with counts, for the sidebar."""
    stocked = select(Sku.card_id).where(Sku.category_id == "single", *_online(enabled))
    cq = select(Card.colors, Card.card_type, Card.cost, Card.rarity, Card.treatment_tags).where(Card.set_id == set_id, Card.delisted_at.is_(None))
    if in_stock:
        cq = cq.where(Card.id.in_(stocked))
    colors, types, costs, rarities, treatments = {}, {}, {}, {}, {}
    for cl, t, co, r, tt in (await db.execute(cq)).all():
        for x in json.loads(cl or "[]"):
            colors[x] = colors.get(x, 0) + 1
        if t:
            main = t.split("—")[0].strip()
            types[main] = types.get(main, 0) + 1
        if co is not None:
            k = int(co)
            costs[k] = costs.get(k, 0) + 1
        if r:
            rarities[r] = rarities.get(r, 0) + 1
        for x in json.loads(tt or "[]"):
            treatments[x] = treatments.get(x, 0) + 1
    fin = dict((await db.execute(select(Sku.finish, func.count(func.distinct(Sku.card_id))).join(Card, Card.id == Sku.card_id)
                                 .where(Card.set_id == set_id, Sku.category_id == "single", *_online(enabled)).group_by(Sku.finish))).all())
    cond = dict((await db.execute(select(Sku.condition, func.count(func.distinct(Sku.card_id))).join(Card, Card.id == Sku.card_id)
                                  .where(Card.set_id == set_id, Sku.category_id == "single", *_online(enabled)).group_by(Sku.condition))).all())
    top = lambda d, n=40: [{"value": k, "count": v} for k, v in sorted(d.items(), key=lambda kv: -kv[1])[:n]]  # noqa: E731
    return {"color": top(colors), "type": top(types, 25), "cost": [{"value": k, "count": v} for k, v in sorted(costs.items())],
            "rarity": top(rarities), "treatment": top(treatments, 15), "finish": top(fin), "condition": top(cond)}


# --- E13 task 4 (R3): sealed tree ------------------------------------------------------------------------------

def _sealed_base(enabled):
    from app.models.catalog import CatalogProduct
    return (select(Sku, CatalogProduct).join(CatalogProduct, CatalogProduct.id == Sku.catalog_product_id)
            .where(Sku.category_id == "sealed", *_online(enabled)))


@router.get("/sealed/games")
async def sealed_games(db: AsyncSession = Depends(get_db)):
    enabled = await enabled_game_ids(db)
    rows = (await db.execute(select(Sku.game_id, func.count()).where(Sku.category_id == "sealed", *_online(enabled))
                             .group_by(Sku.game_id))).all()
    names = dict((await db.execute(select(Game.id, Game.name).where(Game.id.in_(enabled)))).all())
    return [{"game_id": g, "name": names[g], "products": n} for g, n in sorted(rows, key=lambda r: -r[1]) if g in names]


@router.get("/sealed/sets")
async def sealed_sets(game: str, db: AsyncSession = Depends(get_db)):
    from app.models.catalog import CatalogProduct
    enabled = await enabled_game_ids(db)
    g = await _game_or_404(db, game, enabled)
    rows = (await db.execute(
        select(CardSet, func.count(Sku.id)).join(CatalogProduct, CatalogProduct.set_id == CardSet.id)
        .join(Sku, Sku.catalog_product_id == CatalogProduct.id)
        .where(CardSet.game_id == game, Sku.category_id == "sealed", *_online(enabled)).group_by(CardSet.id)
        .order_by(func.coalesce(CardSet.released_at, CardSet.published_on).desc().nullslast(), CardSet.name))).all()
    return {"game": {"id": g.id, "name": g.name},
            "sets": [{"slug": s.slug, "code": s.code, "name": s.name, "released_at": s.released_at or s.published_on,
                      "icon_url": _icon_url(s), "products": n} for s, n in rows]}


@router.get("/sealed/products")
async def sealed_products(game: str, set: str | None = None, q: str | None = None, type: str | None = None,
                          price: str | None = None, sort: str = "name", page: int = Query(1, ge=1, le=1000),
                          db: AsyncSession = Depends(get_db)):
    from app.models.catalog import CatalogProduct
    from app.routers.shop import _images, _product_item
    enabled = await enabled_game_ids(db)
    g = await _game_or_404(db, game, enabled)
    cs = None
    query = _sealed_base(enabled).where(Sku.game_id == game)
    if set:
        cs = (await db.execute(select(CardSet).where(CardSet.slug == f"{game}/{set}".lower()))).scalar_one_or_none()
        if cs is None:
            raise HTTPException(404, {"not_found": "set", "suggestions": []})
        query = query.where(CatalogProduct.set_id == cs.id)
    ptype = func.coalesce(CatalogProduct.product_type_override, CatalogProduct.product_type)
    for w in (q or "").split():
        query = query.where(Sku.name.ilike(f"%{w}%"))
    if type:
        query = query.where(ptype.in_([t for t in type.split(",") if t]))
    if (r := _range(price)) is not None:
        if r[0] is not None:
            query = query.where(Sku.shelf_price_cents >= round(r[0] * 100))
        if r[1] is not None:
            query = query.where(Sku.shelf_price_cents <= round(r[1] * 100))
    sub = query.subquery()
    total = (await db.execute(select(func.count()).select_from(sub))).scalar()
    order = {"price_asc": Sku.shelf_price_cents, "price_desc": Sku.shelf_price_cents.desc(), "new": Sku.created_at.desc()}.get(sort, Sku.name)
    rows = (await db.execute(query.order_by(order, Sku.id).offset((page - 1) * PER_PAGE).limit(PER_PAGE))).all()
    skus = [s for s, _ in rows]
    images = await _images(db, skus)
    types = (await db.execute(select(ptype, func.count()).select_from(CatalogProduct).join(Sku, Sku.catalog_product_id == CatalogProduct.id)
                              .where(Sku.category_id == "sealed", *_online(enabled), Sku.game_id == game,
                                     *([CatalogProduct.set_id == cs.id] if cs else [])).group_by(ptype))).all()
    return {"game": {"id": g.id, "name": g.name},
            "set": {"slug": cs.slug, "code": cs.code, "name": cs.name, "icon_url": _icon_url(cs)} if cs else None,
            "total": total, "page": page, "per_page": PER_PAGE, "items": [_product_item(s, images) for s in skus],
            "facets": {"type": [{"value": t, "count": n} for t, n in sorted(types, key=lambda x: -x[1])]}}
