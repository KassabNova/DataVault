"""Catalog browsing with current prices (E4 R7.3, R10).

Card search stays in routers/cards.py; this router adds set lists, browsing a
set, per-card price detail and the sealed catalog.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.games import is_enabled
from app.database import get_db
from app.services import skus as sku_svc
from app.models.card import Card, CardPopularity
from app.models.catalog import CatalogProduct, CurrentPrice
from app.models.game import CardSet, Game
from app.pricing.effective import price_dicts
from app.settings_registry import get_setting
from app.money import apply_rate

router = APIRouter(prefix="/api/v1", tags=["catalog"])


def card_summary(c: Card) -> dict:
    return {
        "id": c.id, "name": c.name_en, "game_id": c.game_id, "set_id": c.set_id, "rarity": c.rarity,
        "collector_number": c.collector_number, "image_url": c.img_small, "card_type": c.card_type,
        "treatment": c.treatment, "print_group": c.print_group, "slug": c.slug,
    }


async def with_prices(db: AsyncSession, cards: list[Card]) -> list[dict]:
    """Card summaries plus their effective prices per finish."""
    scryfall_games = {g for (g,) in (await db.execute(select(Game.id).where(Game.price_source == "scryfall"))).all()}
    prices = await price_dicts(db, "card", [c.id for c in cards],
                               prefer_scryfall_for={c.id for c in cards if c.game_id in scryfall_games})
    stock = await sku_svc.in_store(db, card_ids=[c.id for c in cards])
    return [{**card_summary(c), "prices": prices.get(c.id, []), "in_store": stock.get(c.id, [])} for c in cards]


@router.get("/sets")
async def list_sets(game: str = Query(...), db: AsyncSession = Depends(get_db)):
    if not await is_enabled(db, game):
        return []
    rows = (await db.execute(
        select(CardSet, func.count(Card.id))
        .outerjoin(Card, (Card.set_id == CardSet.id) & Card.delisted_at.is_(None))
        .where(CardSet.game_id == game)
        .group_by(CardSet.id)
        .order_by(CardSet.published_on.desc().nullslast(), CardSet.name)
    )).all()
    sealed = dict((await db.execute(
        select(CatalogProduct.set_id, func.count()).where(CatalogProduct.game_id == game, CatalogProduct.delisted_at.is_(None))
        .group_by(CatalogProduct.set_id))).all())
    return [{"id": s.id, "name": s.name, "abbreviation": s.abbreviation, "published_on": s.published_on,
             "cards": n, "sealed": sealed.get(s.id, 0)} for s, n in rows]


@router.get("/cards/browse")
async def browse_cards(
    game: str = Query(...), set_id: str | None = None,
    sort: str = Query("number", pattern="^(number|name|price|popular)$"),
    page: int = Query(1, ge=1), per_page: int = Query(48, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    if not await is_enabled(db, game):
        return []
    q = select(Card).where(Card.game_id == game, Card.delisted_at.is_(None))
    if set_id:
        q = q.where(Card.set_id == set_id)
    if sort == "price":
        best = (select(CurrentPrice.subject_id, func.max(func.coalesce(CurrentPrice.market_cents, CurrentPrice.mid_cents)).label("p"))
                .where(CurrentPrice.subject_type == "card").group_by(CurrentPrice.subject_id).subquery())
        q = q.outerjoin(best, best.c.subject_id == Card.id).order_by(best.c.p.desc().nullslast(), Card.name_en)
    elif sort == "popular":                                   # E4 R12
        q = q.outerjoin(CardPopularity, CardPopularity.card_id == Card.id) \
            .order_by(func.coalesce(CardPopularity.score, 0).desc(), Card.name_en)
    elif sort == "name":
        q = q.order_by(Card.name_en)
    else:
        q = q.order_by(Card.set_id, Card.collector_number)
    cards = (await db.execute(q.offset((page - 1) * per_page).limit(per_page))).scalars().all()
    return await with_prices(db, cards)


@router.get("/cards/popular-note")
async def popular_note(game: str | None = None, db: AsyncSession = Depends(get_db)):
    """R12.4: what the «Popular» sort is based on and when it was computed."""
    from app.catalog.popularity import note
    return await note(db, game)


@router.get("/cards/{card_id:path}/prices")
async def card_prices(card_id: str, db: AsyncSession = Depends(get_db)):
    card = await db.get(Card, card_id)
    if card is None:
        raise HTTPException(404, "Card not found")
    rate = await get_setting(db, "usd_to_mxn")
    rows = (await db.execute(select(CurrentPrice).where(
        CurrentPrice.subject_type == "card", CurrentPrice.subject_id == card_id))).scalars().all()
    mx = lambda v: apply_rate(v, rate)  # noqa: E731
    raw = [{
        "finish": r.finish, "label": r.finish_label, "source": r.source, "stale": r.stale, "data_date": r.data_date,
        "usd_cents": {"low": r.low_cents, "mid": r.mid_cents, "high": r.high_cents, "market": r.market_cents},
        "mxn_cents": {"low": mx(r.low_cents), "mid": mx(r.mid_cents), "high": mx(r.high_cents), "market": mx(r.market_cents)},
        "prev_mxn_cents": {"low": mx(r.prev_low_cents), "mid": mx(r.prev_mid_cents),
                           "high": mx(r.prev_high_cents), "market": mx(r.prev_market_cents)},
    } for r in sorted(rows, key=lambda r: (r.finish != "normal", r.source))]
    [summary] = await with_prices(db, [card])
    return {"card": summary, "usd_to_mxn": str(rate), "effective": summary["prices"], "rows": raw}


@router.get("/catalog-products")
async def list_catalog_products(
    game: str = Query(...), set_id: str | None = None, product_type: str | None = None, q: str | None = None,
    page: int = Query(1, ge=1), per_page: int = Query(48, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    if not await is_enabled(db, game):
        return []
    query = select(CatalogProduct).where(CatalogProduct.game_id == game, CatalogProduct.delisted_at.is_(None))
    if set_id:
        query = query.where(CatalogProduct.set_id == set_id)
    if product_type:
        query = query.where(func.coalesce(CatalogProduct.product_type_override, CatalogProduct.product_type) == product_type)
    for word in (q or "").split():
        query = query.where(CatalogProduct.name.ilike(f"%{word}%"))
    products = (await db.execute(query.order_by(CatalogProduct.set_id, CatalogProduct.name)
                                 .offset((page - 1) * per_page).limit(per_page))).scalars().all()
    prices = await price_dicts(db, "product", [p.id for p in products])
    stock = await sku_svc.in_store(db, product_ids=[p.id for p in products])
    return [{
        "id": p.id, "tcgplayer_id": p.tcgplayer_id, "name": p.name, "set_id": p.set_id,
        "product_type": p.effective_type, "upc": p.upc, "image_url": p.img,
        "price": (prices.get(p.id) or [None])[0], "in_store": stock.get(p.id, []),
    } for p in products]


@router.get("/catalog-products/types")
async def catalog_product_types(game: str = Query(...), db: AsyncSession = Depends(get_db)):
    if not await is_enabled(db, game):
        return []
    kind = func.coalesce(CatalogProduct.product_type_override, CatalogProduct.product_type)
    rows = (await db.execute(select(kind, func.count()).where(
        CatalogProduct.game_id == game, CatalogProduct.delisted_at.is_(None)).group_by(kind))).all()
    return [{"product_type": t, "count": n} for t, n in sorted(rows)]
