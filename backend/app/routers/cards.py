from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.card import Card
from app.models.game import CardSet
from app.catalog.games import enabled_game_ids
from app.routers.catalog import with_prices
from app.services.search import ensure_fts_table, rebuild_fts_index, search_fts

router = APIRouter(prefix="/api/v1/cards", tags=["cards"])


@router.get("/search")
async def search_cards(
    q: str = Query(min_length=2),
    game: str | None = None,
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    offset = (page - 1) * per_page
    enabled = await enabled_game_ids(db)
    if game and game not in enabled:
        return []
    in_enabled = Card.game_id.in_(enabled)

    # Handle set:number syntax (e.g., "mh3:42")
    if ':' in q and not q.startswith('mtg:'):
        parts = q.split(':')
        if len(parts) == 2:
            set_code, num = parts[0].strip(), parts[1].strip()
            results = (await db.execute(
                select(Card).where(Card.set_id.ilike(f"%:{set_code}"), Card.collector_number == num,
                                   Card.delisted_at.is_(None), in_enabled).limit(per_page)
            )).scalars().all()
            if results:
                return await with_prices(db, results)

    # Handle collector number pattern (e.g., "168/298")
    if '/' in q and len(q) <= 10:
        results = (await db.execute(
            select(Card).where(Card.collector_number == q, Card.delisted_at.is_(None), in_enabled)
            .where(Card.game_id == game if game else True)
            .limit(per_page)
        )).scalars().all()
        if results:
            return await with_prices(db, results)

    # Try FTS5 first
    try:
        fts_results = await search_fts(db, q, game=game, limit=per_page, offset=offset, games=enabled)
        if fts_results:
            card_ids = [r["card_id"] for r in fts_results]
            cards = (await db.execute(select(Card).where(Card.id.in_(card_ids)))).scalars().all()
            cards_map = {c.id: c for c in cards}
            # Preserve FTS ranking order
            ordered = [cards_map[r["card_id"]] for r in fts_results
                       if r["card_id"] in cards_map and cards_map[r["card_id"]].delisted_at is None]
            return await with_prices(db, ordered)
    except Exception:
        pass  # FTS table may not exist yet, fall back to ILIKE

    # Fallback: ILIKE search (match all words independently)
    query = select(Card).where(Card.delisted_at.is_(None), in_enabled)
    for word in q.split():
        if len(word) >= 2:
            query = query.where(Card.name_en.ilike(f"%{word}%"))
    if game:
        query = query.where(Card.game_id == game)
    results = (await db.execute(query.order_by(Card.name_en).offset(offset).limit(per_page))).scalars().all()
    return await with_prices(db, results)


PRINTINGS_MAX = 120


@router.get("/printings")
async def card_printings(card_id: str, db: AsyncSession = Depends(get_db)):
    """Every printing of the same card (E11 print group), including this one: in store first, then newest set
    first. Used by the kiosk's «Otras impresiones» (not the search results, which can be unrelated cards)."""
    card = await db.get(Card, card_id)
    if card is None or card.game_id not in await enabled_game_ids(db):
        raise HTTPException(404, "card not found")
    if not card.print_group:
        return {"total": 1, "items": await with_prices(db, [card])}
    rows = (await db.execute(
        select(Card).join(CardSet, CardSet.id == Card.set_id)
        .where(Card.game_id == card.game_id, Card.print_group == card.print_group, Card.delisted_at.is_(None))
        .order_by(func.coalesce(CardSet.released_at, CardSet.published_on).desc().nullslast(), Card.collector_number)
    )).scalars().all()
    items = await with_prices(db, list(rows))
    items.sort(key=lambda i: (i["id"] != card_id, not i["in_store"]))     # stable: keeps newest-first inside
    return {"total": len(items), "items": items[:PRINTINGS_MAX]}


@router.post("/search/rebuild-index")
async def rebuild_index(db: AsyncSession = Depends(get_db)):
    """Rebuild the FTS5 search index from all card names."""
    await ensure_fts_table(db)
    count = await rebuild_fts_index(db)
    return {"status": "rebuilt", "entries": count}

