"""E17: price history for staff analytics (market price only), in its own SQLite file `history.db` next to the main
database (owner 2027-01-01), attached to every connection as `hist`. Not in the nightly backup: a weekly copy (D16).

    hist.series  one row per (subject_type, subject_id, finish, source) → a number
    hist.point   (series, day, cents) on the days the market price changed; 84 days kept, plus the last point before
                 the window so an unchanged price still has a reference
    hist.week    (series, week, cents): last price of each ISO week, for series >= US$1 or in stock or on «Buscamos»;
                 `price_history_weeks`
    hist.trend   one row per series: now, 7/28/84 days ago, change %, 84-day min/max, last change day

Days are integers: days since 2000-01-01 (`day_num`). Measured: ~15 bytes per point (vs 106 with text keys).
`update(db, source, day)` runs after a sync has written `current_price` rows with `data_date = day`; `backfill`
replays the TCGCSV day zips on disk through the same SQL. Callers commit.
"""
from __future__ import annotations

import csv
import gzip
import io
import zipfile
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import text

from app.settings_registry import get_setting

WINDOW_DAYS = 84
EPOCH = date(2000, 1, 1)

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS hist.series (id INTEGER PRIMARY KEY, subject_type TEXT NOT NULL, subject_id TEXT NOT NULL, "
    "finish TEXT NOT NULL, source TEXT NOT NULL, UNIQUE (subject_type, subject_id, finish, source))",
    "CREATE TABLE IF NOT EXISTS hist.point (series INTEGER NOT NULL, day INTEGER NOT NULL, cents INTEGER NOT NULL, "
    "PRIMARY KEY (series, day)) WITHOUT ROWID",
    "CREATE TABLE IF NOT EXISTS hist.week (series INTEGER NOT NULL, week INTEGER NOT NULL, cents INTEGER NOT NULL, "
    "PRIMARY KEY (series, week)) WITHOUT ROWID",
    "CREATE TABLE IF NOT EXISTS hist.trend (series INTEGER PRIMARY KEY, source TEXT NOT NULL, cents INTEGER, "
    "d7_cents INTEGER, d28_cents INTEGER, d84_cents INTEGER, chg7_pct REAL, chg28_pct REAL, chg84_pct REAL, "
    "min84_cents INTEGER, max84_cents INTEGER, changed_on INTEGER)",
    "CREATE INDEX IF NOT EXISTS hist.ix_trend_chg7 ON trend (source, chg7_pct)",
    "CREATE INDEX IF NOT EXISTS hist.ix_trend_chg28 ON trend (source, chg28_pct)",
    "CREATE INDEX IF NOT EXISTS hist.ix_trend_chg84 ON trend (source, chg84_pct)",
)


def history_path(main_db: str | None) -> str | None:
    if not main_db or main_db == ":memory:":
        return None
    return str(Path(main_db).with_name("history.db"))


def attach(dbapi_connection, main_db: str | None) -> None:
    """Called on every new SQLite connection (app.database)."""
    path = history_path(main_db)
    if path is None:
        return
    cur = dbapi_connection.cursor()
    cur.execute("ATTACH DATABASE ? AS hist", (path,))
    cur.execute("PRAGMA hist.journal_mode=WAL")
    for stmt in SCHEMA:
        cur.execute(stmt)
    cur.close()


def day_num(d: date | str) -> int:
    return ((date.fromisoformat(d) if isinstance(d, str) else d) - EPOCH).days


def from_num(n: int) -> date:
    return EPOCH + timedelta(days=n)


def week_num(d: date) -> int:
    return day_num(d - timedelta(days=d.weekday()))


SERIES_JOIN = ("JOIN hist.series s ON s.subject_type = f.subject_type AND s.subject_id = f.subject_id "
               "AND s.finish = f.finish AND s.source = f.source")
LAST = "(SELECT p.cents FROM hist.point p WHERE p.series = s.id AND p.day {op} {ref} ORDER BY p.day DESC LIMIT 1)"


async def update(db, source: str, day: str, feed: str | None = None) -> dict:
    """`feed` is a SELECT of (subject_type, subject_id, finish, source, market_cents) for that day; by default today's
    `current_price` rows of the source."""
    d = date.fromisoformat(day)
    feed = feed or ("SELECT subject_type, subject_id, finish, source, market_cents FROM current_price WHERE source = :src "
                    "AND market_cents IS NOT NULL AND COALESCE(data_date, date(fetched_at)) = :day")
    n = day_num(d)
    p = {"src": source, "day": day, "n": n, "w": week_num(d), "d7": n - 7, "d28": n - 28, "d84": n - WINDOW_DAYS}
    f = f"({feed}) f"
    await db.execute(text(f"INSERT OR IGNORE INTO hist.series (subject_type, subject_id, finish, source) "
                          f"SELECT subject_type, subject_id, finish, source FROM {f}"), p)
    await db.execute(text("DELETE FROM hist.point WHERE day = :n AND series IN (SELECT id FROM hist.series WHERE source = :src)"), p)
    r = await db.execute(text(
        f"INSERT INTO hist.point (series, day, cents) SELECT s.id, :n, f.market_cents FROM {f} {SERIES_JOIN} "
        f"WHERE f.market_cents IS NOT {LAST.format(op='<', ref=':n')}"), p)
    points = r.rowcount or 0
    await db.execute(text(
        f"INSERT OR REPLACE INTO hist.week (series, week, cents) SELECT s.id, :w, f.market_cents FROM {f} {SERIES_JOIN} "
        f"WHERE f.market_cents >= 100 "
        f"  OR f.subject_id IN (SELECT card_id FROM sku WHERE card_id IS NOT NULL AND quantity > 0) "
        f"  OR f.subject_id IN (SELECT catalog_product_id FROM sku WHERE catalog_product_id IS NOT NULL AND quantity > 0) "
        f"  OR f.subject_id IN (SELECT card_id FROM buylist_wanted WHERE card_id IS NOT NULL)"), p)
    pct = lambda ref: f"CASE WHEN {ref} > 0 THEN ROUND((m - {ref}) * 100.0 / {ref}, 1) END"  # noqa: E731
    r = await db.execute(text(
        f"INSERT OR REPLACE INTO hist.trend (series, source, cents, d7_cents, d28_cents, d84_cents, chg7_pct, chg28_pct, "
        f"chg84_pct, min84_cents, max84_cents, changed_on) "
        f"SELECT id, source, m, r7, r28, r84, {pct('r7')}, {pct('r28')}, {pct('r84')}, "
        f"MIN(m, COALESCE(lo, m), COALESCE(r84, m)), MAX(m, COALESCE(hi, m), COALESCE(r84, m)), changed_on FROM ("
        f" SELECT s.id, s.source, f.market_cents AS m, "
        f" {LAST.format(op='<=', ref=':d7')} AS r7, {LAST.format(op='<=', ref=':d28')} AS r28, "
        f" {LAST.format(op='<=', ref=':d84')} AS r84, "
        f" (SELECT MIN(p.cents) FROM hist.point p WHERE p.series = s.id AND p.day > :d84) AS lo, "
        f" (SELECT MAX(p.cents) FROM hist.point p WHERE p.series = s.id AND p.day > :d84) AS hi, "
        f" (SELECT MAX(p.day) FROM hist.point p WHERE p.series = s.id) AS changed_on "
        f" FROM {f} {SERIES_JOIN})"), p)
    return {"points": points, "trends": r.rowcount or 0}


async def prune(db, today: date) -> dict:
    cut = day_num(today) - WINDOW_DAYS
    r = await db.execute(text(
        "DELETE FROM hist.point WHERE day < :cut AND EXISTS (SELECT 1 FROM hist.point p2 WHERE "
        "p2.series = point.series AND p2.day > point.day AND p2.day <= :cut)"), {"cut": cut})
    weeks = int(await get_setting(db, "price_history_weeks"))
    w = 0
    if weeks:
        w = (await db.execute(text("DELETE FROM hist.week WHERE week < :cut"),
                              {"cut": week_num(today - timedelta(weeks=weeks))})).rowcount or 0
    return {"points_deleted": r.rowcount or 0, "weeks_deleted": w, **await sizes(db)}


async def sizes(db) -> dict:
    out = {f"{t}_rows": (await db.execute(text(f"SELECT COUNT(*) FROM hist.{t}"))).scalar()
           for t in ("series", "point", "week", "trend")}
    path = (await db.execute(text("SELECT file FROM pragma_database_list WHERE name = 'hist'"))).scalar()
    out["file_bytes"] = Path(path).stat().st_size if path and Path(path).exists() else 0
    return out


# --- daily Scryfall price file (Scryfall keeps no history) -------------------------------------------------------

async def save_scryfall_day(db, data_dir: Path, day: str) -> dict:
    rows = (await db.execute(text("SELECT subject_id, finish, market_cents FROM current_price WHERE source = 'scryfall' "
                                  "AND data_date = :d AND market_cents IS NOT NULL ORDER BY subject_id, finish"), {"d": day})).all()
    folder = data_dir / "scryfall" / "archive"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{day}.csv.gz"
    tmp = path.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["card_id", "finish", "market_cents"])
        w.writerows(rows)
    tmp.replace(path)
    return {"file": path.name, "rows": len(rows), "bytes": path.stat().st_size}


# --- backfill from the files on disk ------------------------------------------------------------------------------

async def _feed_from_tcgcsv_zip(db, zpath: Path, game_id: str) -> int:
    """Load one day zip of one game into the scratch table `hist.feed`, mapped to our cards and products like the sync does."""
    from app.catalog.tcgcsv_apply import finish_of, is_single
    cards = {t: cid for cid, t in (await db.execute(text(
        "SELECT id, tcgplayer_id FROM card WHERE game_id = :g AND tcgplayer_id IS NOT NULL"), {"g": game_id})).all()}
    etched = {t: cid for cid, t in (await db.execute(text(
        "SELECT id, tcgplayer_etched_id FROM card WHERE game_id = :g AND tcgplayer_etched_id IS NOT NULL"), {"g": game_id})).all()}
    products = {t: pid for pid, t in (await db.execute(text(
        "SELECT id, tcgplayer_id FROM catalog_product WHERE game_id = :g AND tcgplayer_id IS NOT NULL"), {"g": game_id})).all()}
    rows = {}
    with zipfile.ZipFile(zpath) as z:
        for name in z.namelist():
            if not name.endswith(".csv") or not Path(name).stem.isdigit():
                continue
            for r in csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8")):
                try:
                    pid, market = int(r.get("productId") or 0), r.get("marketPrice") or ""
                    cents = round(float(market) * 100) if market else None
                except ValueError:
                    continue
                if not cents:
                    continue
                single = is_single(r)
                if single and pid in etched and pid not in cards:
                    key = ("card", etched[pid], "etched")
                elif single and pid in cards:
                    key = ("card", cards[pid], finish_of(r.get("subTypeName") or "", True))
                elif not single and pid in products:
                    key = ("product", products[pid], "none")
                else:
                    continue
                rows[key] = cents
    await db.execute(text("DELETE FROM hist.feed"))
    if rows:
        await db.execute(text("INSERT INTO hist.feed VALUES (:t, :s, :f, 'tcgcsv', :c)"),
                         [{"t": t, "s": s, "f": f, "c": c} for (t, s, f), c in rows.items()])
    return len(rows)


async def backfill_tcgcsv(db, archive_root: Path, game_ids: list[str]) -> dict:
    """Replay every TCGCSV day zip on disk, oldest first, then today's current prices. Resets TCGCSV history first."""
    await db.execute(text("CREATE TABLE IF NOT EXISTS hist.feed (subject_type TEXT, subject_id TEXT, finish TEXT, "
                          "source TEXT, market_cents INTEGER)"))
    await db.execute(text("DELETE FROM hist.point WHERE series IN (SELECT id FROM hist.series WHERE source = 'tcgcsv')"))
    await db.execute(text("DELETE FROM hist.week WHERE series IN (SELECT id FROM hist.series WHERE source = 'tcgcsv')"))
    days: dict[str, list[tuple[str, Path]]] = {}
    for g in game_ids:
        for z in sorted((archive_root / g).glob("*.zip")):
            days.setdefault(z.stem, []).append((g, z))
    done = []
    for day in sorted(days):
        n = 0
        await db.execute(text("DELETE FROM hist.feed"))
        merged: list[dict] = []
        for g, z in days[day]:
            n += await _feed_from_tcgcsv_zip(db, z, g)
            merged += [dict(r._mapping) for r in (await db.execute(text("SELECT * FROM hist.feed"))).all()]
        await db.execute(text("DELETE FROM hist.feed"))
        if merged:
            await db.execute(text("INSERT INTO hist.feed VALUES (:subject_type, :subject_id, :finish, :source, :market_cents)"), merged)
        r = await update(db, "tcgcsv", day, feed="SELECT * FROM hist.feed")
        await db.commit()
        done.append({"day": day, "prices": n, **r})
    current = (await db.execute(text("SELECT MAX(data_date) FROM current_price WHERE source = 'tcgcsv'"))).scalar()
    if current and current not in days:
        done.append({"day": current, **await update(db, "tcgcsv", current)})
        await db.commit()
    return {"days": len(done), "detail": done}
