"""E4 task 5c: popular cards (store sales, views, market movement)."""
from datetime import date, datetime

from sqlalchemy import text

from app.catalog import popularity
from app.models.card import Card, CardPopularity
from app.models.game import CardSet, Game


async def _cards(db):
    g = await db.get(Game, "riftbound")
    if g is None:
        db.add(Game(id="riftbound", name="Riftbound", catalog_source="tcgcsv", price_source="tcgcsv", enabled=True))
    else:
        g.enabled = True
    db.add(CardSet(id="riftbound:pop", game_id="riftbound", code="pop", name="Pop"))
    db.add_all([Card(id=f"riftbound:pop:{n}", game_id="riftbound", set_id="riftbound:pop", collector_number=str(n), name_en=f"Pop {n}")
                for n in (1, 2, 3)])
    await db.commit()


async def _price(db, cid, day, cents, prev):
    await db.execute(text("INSERT INTO current_price (subject_type, subject_id, finish, source, market_cents, prev_market_cents, currency, fetched_at, data_date, stale) "
                          "VALUES ('card', :c, 'normal', 'tcgcsv', :m, :p, 'USD', :t, :d, 0) ON CONFLICT (subject_type, subject_id, finish, source) "
                          "DO UPDATE SET market_cents = :m, prev_market_cents = :p, data_date = :d"),
                     {"c": cid, "m": cents, "p": prev, "t": datetime(2026, 12, 1), "d": day})


async def test_scores_views_moves_and_sort(client, anon, db):
    await _cards(db)
    # card 1: viewed 3 times (one by a bot, not counted); card 2: market moved on two data days; card 3: tiny move only
    for ua in ("Mozilla/5.0", "Mozilla/5.0", "Mozilla/5.0", "facebookexternalhit/1.1"):
        await anon.get("/api/v1/public/shop/card", params={"id": "riftbound:pop:1"}, headers={"User-Agent": ua})
    await _price(db, "riftbound:pop:2", "2026-12-20", 110, 100)
    await _price(db, "riftbound:pop:3", "2026-12-20", 1001, 1000)       # 0.1 %: not a move
    await db.commit()
    s = await popularity.run(db, date(2026, 12, 20))
    await db.commit()
    assert s["moved_today"] == 1
    await _price(db, "riftbound:pop:2", "2026-12-21", 120, 110)
    await db.commit()
    await popularity.run(db, date(2026, 12, 21))
    await popularity.run(db, date(2026, 12, 21))                         # same data day again: not counted twice
    await db.commit()
    db.expire_all()
    p1, p2, p3 = [await db.get(CardPopularity, f"riftbound:pop:{n}") for n in (1, 2, 3)]
    assert (p1.views_30d, p1.score) == (3, 3)
    assert (p2.moves_14d, p2.moves_mask, p2.score, p2.data_date) == (2, 0b11, 6, "2026-12-21")
    assert p3.moves_14d == 0 and p3.score == 0
    browse = (await client.get("/api/v1/cards/browse", params={"game": "riftbound", "set_id": "riftbound:pop", "sort": "popular"})).json()
    assert [c["id"] for c in browse] == ["riftbound:pop:2", "riftbound:pop:1", "riftbound:pop:3"]
    note = (await client.get("/api/v1/cards/popular-note", params={"game": "riftbound"})).json()
    assert note["computed_on"] == "2026-12-21" and note["cards_with_score"] >= 2 and "14" in note["text"]
    # a gap of three data days shifts the mask by three
    await _price(db, "riftbound:pop:2", "2026-12-24", 121, 120)
    await db.commit()
    await popularity.run(db, date(2026, 12, 24))
    await db.commit()
    db.expire_all()
    assert (await db.get(CardPopularity, "riftbound:pop:2")).moves_mask == 0b11000
