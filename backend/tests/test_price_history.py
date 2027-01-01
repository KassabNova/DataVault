"""E17 task 2: change-only daily points, weekly points, trends, prune."""
from datetime import date, datetime

from sqlalchemy import text

from app.pricing import history


async def _price(db, sid, cents, day, source="tcgcsv", finish="normal"):
    await db.execute(text(
        "INSERT INTO current_price (subject_type, subject_id, finish, source, market_cents, currency, fetched_at, data_date, stale) "
        "VALUES ('card', :s, :f, :src, :c, 'USD', :t, :d, 0) ON CONFLICT (subject_type, subject_id, finish, source) "
        "DO UPDATE SET market_cents = excluded.market_cents, data_date = excluded.data_date, fetched_at = excluded.fetched_at"),
        {"s": sid, "f": finish, "src": source, "c": cents, "t": datetime.utcnow(), "d": day})


async def _rows(db, sql, **p):
    return (await db.execute(text(sql), p)).all()


async def test_points_trend_week_and_prune(db):
    days = {"2026-10-01": 1000, "2026-12-01": 1000, "2026-12-20": 1200, "2026-12-27": 1200, "2027-01-03": 1500}
    for d, c in days.items():
        await _price(db, "x:1", c, d)
        await _price(db, "x:cheap", 50, d)
        await history.update(db, "tcgcsv", d)
    await history.update(db, "tcgcsv", "2027-01-03")                     # re-run the same day: no duplicate
    pts = await _rows(db, "SELECT day, market_cents FROM price_point WHERE subject_id = 'x:1' ORDER BY day")
    assert pts == [("2026-10-01", 1000), ("2026-12-20", 1200), ("2027-01-03", 1500)]   # only the changes
    t = (await _rows(db, "SELECT market_cents, d7_cents, d28_cents, d84_cents, chg7_pct, chg28_pct, min84_cents, max84_cents, changed_on "
                         "FROM price_trend WHERE subject_id = 'x:1'"))[0]
    assert t == (1500, 1200, 1000, 1000, 25.0, 50.0, 1000, 1500, "2027-01-03")
    weeks = await _rows(db, "SELECT subject_id, week FROM price_week ORDER BY subject_id, week")
    assert ("x:1", "2026-12-28") in weeks and not any(s == "x:cheap" for s, _ in weeks)   # < US$1 not kept weekly
    # prune: Oct 1 goes; Dec 20 stays as the last point before the cutoff (the reference)
    r = await history.prune(db, date(2027, 3, 20))
    left = await _rows(db, "SELECT day FROM price_point WHERE subject_id = 'x:1' ORDER BY day")
    assert left == [("2026-12-20",), ("2027-01-03",)] and r["points_deleted"] >= 1
    # the cheap series keeps its single point (its reference)
    assert await _rows(db, "SELECT day FROM price_point WHERE subject_id = 'x:cheap'") == [("2026-10-01",)]
