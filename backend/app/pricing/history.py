"""E17: price history for staff analytics (market price only).

    price_point  one row per series (subject, finish, source) on the days its market price changed; 84 days kept,
                 plus the last point before the window, so an unchanged price still has a reference
    price_week   last price of each ISO week, for series >= US$1 or in stock or on «Buscamos»; `price_history_weeks`
    price_trend  one row per series: now, 7/28/84 days ago, change %, 84-day min/max, last change day

`update(db, source, day)` runs after a sync has written `current_price` rows with `data_date = day`. All bulk SQL.
`current_price` itself is not touched. Callers commit.
"""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import text

from app.settings_registry import get_setting

WINDOW_DAYS = 84
KEY = "subject_type, subject_id, finish, source"
SAME = "p.subject_type = cp.subject_type AND p.subject_id = cp.subject_id AND p.finish = cp.finish AND p.source = cp.source"


def monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _ref(alias: str, day_sql: str) -> str:
    return (f"(SELECT p.market_cents FROM price_point p WHERE {SAME} AND p.day <= {day_sql} "
            f"ORDER BY p.day DESC LIMIT 1) AS {alias}")


async def update(db, source: str, day: str) -> dict:
    d = date.fromisoformat(day)
    params = {"src": source, "day": day, "week": monday(d).isoformat(),
              "d7": (d - timedelta(days=7)).isoformat(), "d28": (d - timedelta(days=28)).isoformat(),
              "d84": (d - timedelta(days=WINDOW_DAYS)).isoformat()}
    today = f"cp.source = :src AND cp.market_cents IS NOT NULL AND COALESCE(cp.data_date, date(cp.fetched_at)) = :day"
    # 1. a point only when the price changed since the last point before today (re-runs replace today's)
    await db.execute(text("DELETE FROM price_point WHERE source = :src AND day = :day"), params)
    r = await db.execute(text(
        f"INSERT INTO price_point ({KEY}, day, market_cents) "
        f"SELECT cp.subject_type, cp.subject_id, cp.finish, cp.source, :day, cp.market_cents FROM current_price cp "
        f"WHERE {today} AND cp.market_cents IS NOT (SELECT p.market_cents FROM price_point p WHERE {SAME} AND p.day < :day "
        f"ORDER BY p.day DESC LIMIT 1)"), params)
    points = r.rowcount or 0
    # 2. this week's point (last price of the week wins), only for series worth keeping long
    await db.execute(text(
        f"INSERT OR REPLACE INTO price_week ({KEY}, week, market_cents) "
        f"SELECT cp.subject_type, cp.subject_id, cp.finish, cp.source, :week, cp.market_cents FROM current_price cp "
        f"WHERE {today} AND (cp.market_cents >= 100 "
        f"  OR cp.subject_id IN (SELECT card_id FROM sku WHERE card_id IS NOT NULL AND quantity > 0) "
        f"  OR cp.subject_id IN (SELECT catalog_product_id FROM sku WHERE catalog_product_id IS NOT NULL AND quantity > 0) "
        f"  OR cp.subject_id IN (SELECT card_id FROM buylist_wanted WHERE card_id IS NOT NULL))"), params)
    # 3. the summary row
    pct = lambda ref: f"CASE WHEN {ref} > 0 THEN ROUND((m - {ref}) * 100.0 / {ref}, 1) END"  # noqa: E731
    r = await db.execute(text(
        f"INSERT OR REPLACE INTO price_trend ({KEY}, market_cents, d7_cents, d28_cents, d84_cents, chg7_pct, chg28_pct, "
        f"chg84_pct, min84_cents, max84_cents, changed_on) "
        f"SELECT subject_type, subject_id, finish, source, m, r7, r28, r84, {pct('r7')}, {pct('r28')}, {pct('r84')}, "
        f"MIN(m, COALESCE(lo, m), COALESCE(r84, m)), MAX(m, COALESCE(hi, m), COALESCE(r84, m)), changed_on FROM ("
        f" SELECT cp.subject_type, cp.subject_id, cp.finish, cp.source, cp.market_cents AS m, "
        f" {_ref('r7', ':d7')}, {_ref('r28', ':d28')}, {_ref('r84', ':d84')}, "
        f" (SELECT MIN(p.market_cents) FROM price_point p WHERE {SAME} AND p.day > :d84) AS lo, "
        f" (SELECT MAX(p.market_cents) FROM price_point p WHERE {SAME} AND p.day > :d84) AS hi, "
        f" (SELECT MAX(p.day) FROM price_point p WHERE {SAME}) AS changed_on "
        f" FROM current_price cp WHERE {today})"), params)
    return {"points": points, "trends": r.rowcount or 0}


async def prune(db, today: date) -> dict:
    """Daily points older than 84 days go, except each series' last point at or before the cutoff (its reference);
    weekly points older than `price_history_weeks` (0 = keep forever) go."""
    cut = (today - timedelta(days=WINDOW_DAYS)).isoformat()
    r = await db.execute(text(
        "DELETE FROM price_point WHERE day < :cut AND EXISTS (SELECT 1 FROM price_point p2 WHERE "
        "p2.subject_type = price_point.subject_type AND p2.subject_id = price_point.subject_id AND "
        "p2.finish = price_point.finish AND p2.source = price_point.source AND p2.day > price_point.day AND p2.day <= :cut)"),
        {"cut": cut})
    weeks = int(await get_setting(db, "price_history_weeks"))
    w = 0
    if weeks:
        w = (await db.execute(text("DELETE FROM price_week WHERE week < :cut"),
                              {"cut": monday(today - timedelta(weeks=weeks)).isoformat()})).rowcount or 0
    return {"points_deleted": r.rowcount or 0, "weeks_deleted": w, **await sizes(db)}


async def sizes(db) -> dict:
    out = {}
    for t in ("price_point", "price_week", "price_trend"):
        out[f"{t}_rows"] = (await db.execute(text(f"SELECT COUNT(*) FROM {t}"))).scalar()
    return out
