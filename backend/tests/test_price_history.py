"""E17: price history in its own file (hist), numbered series, change-only points, weeks, trends, prune, backfill."""
import csv
import gzip
import io
import zipfile
from datetime import date, datetime

from sqlalchemy import text

from app.pricing import history
from app.pricing.history import day_num


async def _price(db, sid, cents, day, source="tcgcsv", finish="normal"):
    await db.execute(text(
        "INSERT INTO current_price (subject_type, subject_id, finish, source, market_cents, currency, fetched_at, data_date, stale) "
        "VALUES ('card', :s, :f, :src, :c, 'USD', :t, :d, 0) ON CONFLICT (subject_type, subject_id, finish, source) "
        "DO UPDATE SET market_cents = excluded.market_cents, data_date = excluded.data_date, fetched_at = excluded.fetched_at"),
        {"s": sid, "f": finish, "src": source, "c": cents, "t": datetime.utcnow(), "d": day})


async def _rows(db, sql, **p):
    return (await db.execute(text(sql), p)).all()


async def test_points_trend_week_prune_in_own_file(db):
    days = {"2026-10-01": 1000, "2026-12-01": 1000, "2026-12-20": 1200, "2026-12-27": 1200, "2027-01-03": 1500}
    for d, c in days.items():
        await _price(db, "x:1", c, d)
        await _price(db, "x:cheap", 50, d)
        await history.update(db, "tcgcsv", d)
    await history.update(db, "tcgcsv", "2027-01-03")                     # a re-run the same day adds nothing
    await db.commit()
    sid = (await _rows(db, "SELECT id FROM hist.series WHERE subject_id = 'x:1'"))[0][0]
    pts = await _rows(db, "SELECT day, cents FROM hist.point WHERE series = :s ORDER BY day", s=sid)
    assert pts == [(day_num("2026-10-01"), 1000), (day_num("2026-12-20"), 1200), (day_num("2027-01-03"), 1500)]
    t = (await _rows(db, "SELECT cents, d7_cents, d28_cents, d84_cents, chg7_pct, chg28_pct, min84_cents, max84_cents, changed_on "
                         "FROM hist.trend WHERE series = :s", s=sid))[0]
    assert t == (1500, 1200, 1000, 1000, 25.0, 50.0, 1000, 1500, day_num("2027-01-03"))
    weeks = {w for (w,) in await _rows(db, "SELECT week FROM hist.week WHERE series = :s", s=sid)}
    assert day_num("2026-12-28") in weeks
    cheap = (await _rows(db, "SELECT id FROM hist.series WHERE subject_id = 'x:cheap'"))[0][0]
    assert await _rows(db, "SELECT * FROM hist.week WHERE series = :s", s=cheap) == []      # < US$1: no weekly
    assert await _rows(db, "SELECT name FROM sqlite_master WHERE name = 'point'") == []    # not in the main database
    r = await history.prune(db, date(2027, 3, 20))                       # Oct 1 goes; Dec 20 stays as the reference
    await db.commit()
    assert [d for (d,) in await _rows(db, "SELECT day FROM hist.point WHERE series = :s ORDER BY day", s=sid)] == \
        [day_num("2026-12-20"), day_num("2027-01-03")]
    assert r["series_rows"] == 2 and r["file_bytes"] > 0


async def test_backfill_from_tcgcsv_zips_and_scryfall_file(db, tmp_path):
    from app.models.card import Card
    from app.models.game import CardSet, Game
    if await db.get(Game, "riftbound") is None:
        db.add(Game(id="riftbound", name="Riftbound", catalog_source="tcgcsv", price_source="tcgcsv", enabled=True))
    db.add(CardSet(id="riftbound:bf", game_id="riftbound", code="bf", name="BF"))
    db.add(Card(id="riftbound:bf:1", game_id="riftbound", set_id="riftbound:bf", collector_number="1", name_en="Uno", tcgplayer_id=777))
    await db.commit()
    arch = tmp_path / "archive" / "riftbound"
    arch.mkdir(parents=True)
    for day, price in (("2026-12-20", "2.00"), ("2026-12-21", "2.00"), ("2026-12-22", "3.50")):
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=["productId", "name", "subTypeName", "extNumber", "extRarity", "marketPrice"])
        w.writeheader()
        w.writerow({"productId": "777", "name": "Uno", "subTypeName": "Normal", "extNumber": "1", "extRarity": "C", "marketPrice": price})
        w.writerow({"productId": "999", "name": "Otra", "subTypeName": "Normal", "extNumber": "2", "extRarity": "C", "marketPrice": "1"})
        with zipfile.ZipFile(arch / f"{day}.zip", "w") as z:
            z.writestr("24344.csv", buf.getvalue())
    r = await history.backfill_tcgcsv(db, tmp_path / "archive", ["riftbound"])
    assert r["days"] == 3
    pts = await _rows(db, "SELECT p.day, p.cents FROM hist.point p JOIN hist.series s ON s.id = p.series "
                          "WHERE s.subject_id = 'riftbound:bf:1' ORDER BY p.day")
    assert pts == [(day_num("2026-12-20"), 200), (day_num("2026-12-22"), 350)]
    # the daily Scryfall price file
    await _price(db, "mtg:x:1", 1234, "2027-01-01", source="scryfall")
    f = await history.save_scryfall_day(db, tmp_path, "2027-01-01")
    with gzip.open(tmp_path / "scryfall" / "archive" / "2027-01-01.csv.gz", "rt") as fh:
        assert list(csv.reader(fh))[1] == ["mtg:x:1", "normal", "1234"] and f["rows"] == 1


async def test_market_apis_filters_and_staff_only(db, client, anon):
    from app.models.card import Card
    from app.models.game import CardSet, Game
    if await db.get(Game, "riftbound") is None:
        db.add(Game(id="riftbound", name="Riftbound", catalog_source="tcgcsv", price_source="tcgcsv", enabled=True))
    db.add(CardSet(id="riftbound:mk", game_id="riftbound", code="mk", name="Mercado"))
    for i in range(1, 5):
        db.add(Card(id=f"riftbound:mk:{i}", game_id="riftbound", set_id="riftbound:mk", collector_number=str(i), name_en=f"C{i}"))
    await db.commit()
    before = {1: 1000, 2: 1000, 3: 20, 4: 1000}      # 3: tiny reference (bad data); 4 falls
    after = {1: 1500, 2: 1100, 3: 5000, 4: 500}
    for i, c in before.items():
        await _price(db, f"riftbound:mk:{i}", c, "2026-12-20")
    await history.update(db, "tcgcsv", "2026-12-20")
    for i, c in after.items():
        await _price(db, f"riftbound:mk:{i}", c, "2026-12-27")
    await history.update(db, "tcgcsv", "2026-12-27")
    await db.commit()
    up = (await client.get("/api/v1/market/movers", params={"game": "riftbound", "window": 7})).json()
    assert [i["card_id"] for i in up["items"]] == ["riftbound:mk:1", "riftbound:mk:2"] and up["items"][0]["change_pct"] == 50.0
    assert (await client.get("/api/v1/market/movers", params={"window": 7, "set": "MK"})).json()["total"] == 2
    assert (await client.get("/api/v1/market/movers", params={"window": 7, "set": "otro"})).json()["total"] == 0
    assert (await client.get("/api/v1/market/movers", params={"window": 7, "rarity": "Rare"})).json()["total"] == 0
    allc = (await client.get("/api/v1/market/movers", params={"window": 7, "dir": "all", "min_cents": 0, "sort": "name"})).json()
    assert [i["card_id"] for i in allc["items"]] == [f"riftbound:mk:{i}" for i in (1, 2, 3, 4)]
    assert (await client.get("/api/v1/market/movers", params={"dir": "all", "q": "C4", "min_cents": 0})).json()["total"] == 1
    down = (await client.get("/api/v1/market/movers", params={"window": 7, "dir": "down"})).json()
    assert [i["card_id"] for i in down["items"]] == ["riftbound:mk:4"]
    h = (await client.get("/api/v1/market/history/riftbound:mk:1")).json()
    assert [p["usd_cents"] for p in h["series"][0]["daily"]] == [1000, 1500]
    tr = (await client.get("/api/v1/market/trends", params={"card_ids": "riftbound:mk:1,riftbound:mk:4"})).json()
    assert tr["riftbound:mk:4|normal"]["chg7_pct"] == -50.0
    r = await client.post("/api/v1/skus", json={"source": "card", "card_id": "riftbound:mk:4", "condition": "NM", "quantity": 1, "shelf_price_cents": 20000})
    assert r.status_code == 201
    sw = (await client.get("/api/v1/market/stock-watch", params={"window": 7})).json()
    assert [i["name"].split(" · ")[0] for i in sw["items"]] == ["C4"]
    anon.cookies.clear()
    assert (await anon.get("/api/v1/market/movers")).status_code == 401
