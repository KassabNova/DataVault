"""E4 task 8: Scryfall ids and prices for MTG; TCGCSV secondary prices (etched) and MTG sealed."""
from datetime import datetime, timedelta

from sqlalchemy import select

from app.catalog.scryfall_sync import apply_bulk
from app.catalog.sealed_rules import classify
from app.models.card import Card
from app.models.catalog import CatalogProduct, CurrentPrice
from app.models.game import CardSet, Game


async def _mtg(db):
    if await db.get(Game, "mtg") is None:
        db.add(Game(id="mtg", name="Magic", catalog_source="scryfall", price_source="scryfall", tcgcsv_category_id=1))
    if await db.get(CardSet, "mtg:eoe") is None:
        db.add(CardSet(id="mtg:eoe", game_id="mtg", code="eoe", name="Edge of Eternities"))
    db.add_all([Card(id=f"mtg:eoe:{n}", game_id="mtg", set_id="mtg:eoe", collector_number=str(n), name_en=f"Carta {n}") for n in (1, 2, 3)])
    await db.commit()


BULK = [
    {"set": "eoe", "collector_number": "1", "layout": "normal", "tcgplayer_id": 1001, "prices": {"usd": "0.25", "usd_foil": "1.10"}},
    {"set": "eoe", "collector_number": "2", "layout": "normal", "tcgplayer_id": 1002, "tcgplayer_etched_id": 2002,
     "prices": {"usd": "3.00", "usd_etched": "12.50"}},
    {"set": "eoe", "collector_number": "3", "layout": "token", "prices": {}},
    {"set": "eoe", "collector_number": "9", "layout": "normal", "tcgplayer_id": 1009, "prices": {"usd": "1"}},    # not in our catalog
    {"set": "eoe", "collector_number": "1", "layout": "normal", "digital": True, "prices": {"usd": "9"}},
]


async def _prices(db, cid):
    return {(p.finish, p.source): p for p in (await db.execute(select(CurrentPrice).where(CurrentPrice.subject_id == cid))).scalars()}


async def test_apply_bulk_ids_prices_and_coverage(db):
    await _mtg(db)
    day1 = datetime(2026, 12, 29, 10)
    s = await apply_bulk(db, BULK, day1)
    await db.commit()
    assert (s["known"], s["with_tcgplayer_id"], s["with_etched_id"], s["prices"]) == (3, 2, 1, 4)
    assert s["missing_ids_by_layout"] == {"token": 1} and s["coverage_pct"] == 66.7
    c2 = await db.get(Card, "mtg:eoe:2")
    assert (c2.tcgplayer_id, c2.tcgplayer_etched_id) == (1002, 2002)
    p = await _prices(db, "mtg:eoe:2")
    assert p[("normal", "scryfall")].market_cents == 300 and p[("etched", "scryfall")].market_cents == 1250
    # next day: new price, previous kept; same day rerun doesn't shift it
    bulk2 = [dict(BULK[0], prices={"usd": "0.40"})]
    await apply_bulk(db, bulk2, day1 + timedelta(days=1))
    await apply_bulk(db, bulk2, day1 + timedelta(days=1, hours=2))
    await db.commit()
    db.expire_all()
    n = (await _prices(db, "mtg:eoe:1"))[("normal", "scryfall")]
    assert (n.market_cents, n.prev_market_cents) == (40, 25)
    # four days later the foil price (not in the file any more) is stale
    await apply_bulk(db, bulk2, day1 + timedelta(days=5))
    await db.commit()
    db.expire_all()
    p1 = await _prices(db, "mtg:eoe:1")
    assert p1[("foil", "scryfall")].stale and not p1[("normal", "scryfall")].stale


async def test_effective_price_uses_scryfall_for_mtg(client, db):
    await _mtg(db)
    await apply_bulk(db, BULK, datetime.utcnow())
    db.add(CurrentPrice(subject_type="card", subject_id="mtg:eoe:2", finish="normal", source="tcgcsv", market_cents=280,
                        fetched_at=datetime.utcnow(), currency="USD", stale=False))
    await db.commit()
    from app.pricing.effective import price_dicts
    eff = (await price_dicts(db, "card", ["mtg:eoe:2"], prefer_scryfall_for={"mtg:eoe:2"}))["mtg:eoe:2"]
    assert {(e["finish"], e["source"], e["usd_cents"]) for e in eff} == {("normal", "scryfall", 300), ("etched", "scryfall", 1250)}


async def test_tcgcsv_mtg_etched_and_sealed(db):
    from app.catalog.tcgcsv_apply import TcgcsvApplier
    from app.tcgcsv.parse import Group
    await _mtg(db)
    await apply_bulk(db, BULK, datetime.utcnow())
    await db.commit()
    game = await db.get(Game, "mtg")
    g = Group(group_id=777, name="Edge of Eternities", abbreviation="EOE", is_supplemental=False, published_on=None, modified_on=None)
    ap = TcgcsvApplier()
    await ap.apply_groups(db, game, [g])
    row = lambda pid, name, sub, num, market: {"productId": str(pid), "name": name, "cleanName": name, "subTypeName": sub, "extNumber": num,  # noqa: E731
                                                "extRarity": "C" if num else "", "lowPrice": "", "midPrice": "", "highPrice": "", "marketPrice": market,
                                                "imageUrl": "", "url": "", "groupId": "777"}
    rows = [row(1001, "Carta 1", "Normal", "1", "0.30"), row(1001, "Carta 1", "Foil", "1", "1.00"), row(2002, "Carta 2 (Foil Etched)", "Foil", "2", "11.00"),
            row(5555, "Carta suelta desconocida", "Normal", "99", "1.00"), row(8000, "Edge of Eternities Play Booster Box", "Normal", "", "120.00")]
    stats = await ap.apply_products(db, game, g, rows, "2026-12-29")
    await db.commit()
    assert stats["singles_unmatched"] == 1 and stats["sealed_added"] == 1
    p1, p2 = await _prices(db, "mtg:eoe:1"), await _prices(db, "mtg:eoe:2")
    assert p1[("normal", "tcgcsv")].market_cents == 30 and p1[("foil", "tcgcsv")].market_cents == 100
    assert p2[("etched", "tcgcsv")].market_cents == 1100 and ("foil", "tcgcsv") not in p2
    box = (await db.execute(select(CatalogProduct).where(CatalogProduct.tcgplayer_id == 8000))).scalar_one()
    assert box.product_type == "box"


def test_mtg_sealed_rules():
    assert classify("mtg", "Foundations Play Booster Box") == "box"
    assert classify("mtg", "Duskmourn Collector Booster Display") == "box"
    assert classify("mtg", "Bloomburrow Bundle") == "bundle"
    assert classify("mtg", "Edge of Eternities Commander Deck - World Shaper") == "deck"
    assert classify("mtg", "Aetherdrift Play Booster Pack") == "pack"
    assert classify("mtg", "Tarkir Dragonstorm Prerelease Pack") == "event_kit"
    assert classify("mtg", "Foundations Play Booster Box Case") == "case"
