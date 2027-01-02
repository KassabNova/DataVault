"""E17 R3: staff price analytics from the history file (`hist`). Staff only; never on customer pages.

Movers are filtered so bad source data doesn't fill the top: the price now AND the reference price must both be at
least `min_cents` (default US$2), and jumps above `max_pct` (default 300 %) are left out unless asked for.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.money import apply_rate
from app.pricing.history import WINDOW_DAYS, from_num
from app.settings_registry import get_setting

router = APIRouter(prefix="/api/v1/market", tags=["pricing"])      # staff (mounted in main)
WINDOWS = {7: ("chg7_pct", "d7_cents"), 28: ("chg28_pct", "d28_cents"), 84: ("chg84_pct", "d84_cents")}
PAGE = 50


def _iso(n):
    return from_num(n).isoformat() if n is not None else None


@router.get("/movers")
async def movers(game: str | None = None, window: int = 7, dir: str = "up", sort: str = "change", min_cents: int = Query(200, ge=0),
                 max_pct: float = Query(300, ge=0), set_id: str | None = None, set: str | None = None, rarity: str | None = None,
                 in_stock: bool = False, wanted: bool = False, q: str | None = None, page: int = Query(1, ge=1),
                 db: AsyncSession = Depends(get_db)):
    if window not in WINDOWS or dir not in ("up", "down", "all"):
        raise HTTPException(422, "window 7|28|84, dir up|down|all")
    chg, ref = WINDOWS[window]
    if dir == "all":            # every card with a price (search), whatever it did
        where = ["t.cents >= :min", "s.subject_type = 'card'"]
    else:
        where = [f"t.{chg} IS NOT NULL", "t.cents >= :min", f"t.{ref} >= :min", "s.subject_type = 'card'",
                 f"t.{chg} {'>' if dir == 'up' else '<'} 0"]
    if max_pct and dir != "all":
        where.append(f"ABS(t.{chg}) <= :max")
    p = {"min": min_cents, "max": max_pct, "off": (page - 1) * PAGE, "lim": PAGE}
    for k, col in (("game", "c.game_id"), ("set_id", "c.set_id"), ("rarity", "c.rarity")):
        v = {"game": game, "set_id": set_id, "rarity": rarity}[k]
        if v:
            where.append(f"{col} = :{k}")
            p[k] = v
    if set:                                   # set code as printed (dmu, ogn…) or part of the set name
        where.append("(LOWER(cs.code) = :setc OR cs.name LIKE :setn)")
        p["setc"], p["setn"] = set.strip().lower(), f"%{set.strip()}%"
    if q:
        where.append("c.name_en LIKE :q")
        p["q"] = f"%{q.strip()}%"
    if in_stock:
        where.append("EXISTS (SELECT 1 FROM sku k WHERE k.card_id = c.id AND k.finish = s.finish AND k.quantity > 0)")
    if wanted:
        where.append("EXISTS (SELECT 1 FROM buylist_wanted w WHERE w.card_id = c.id OR w.set_id = c.set_id)")
    # analytics read TCGCSV for every game, MTG too: it's TCGplayer market like Scryfall's price and has the history
    where.append("s.source = 'tcgcsv'")
    base = (f"FROM hist.trend t JOIN hist.series s ON s.id = t.series JOIN card c ON c.id = s.subject_id "
            f"JOIN card_set cs ON cs.id = c.set_id WHERE {' AND '.join(where)}")
    total = (await db.execute(text(f"SELECT COUNT(*) {base}"), p)).scalar()
    order = {"name": "c.name_en, cs.code, c.collector_number", "price_desc": "t.cents DESC", "price_asc": "t.cents ASC",
             "change_desc": f"t.{chg} DESC NULLS LAST", "change_asc": f"t.{chg} ASC NULLS LAST"}.get(
        sort, f"t.{chg} {'DESC' if dir != 'down' else 'ASC'}" + (" NULLS LAST" if dir == "all" else "") + ", t.cents DESC")
    rows = (await db.execute(text(
        f"SELECT s.id, c.id, c.name_en, c.game_id, cs.code, cs.name, c.collector_number, c.rarity, c.treatment, s.finish, "
        f"c.slug, COALESCE(c.local_thumb, c.image_url_small), t.cents, t.{ref}, t.{chg}, t.min84_cents, t.max84_cents, t.changed_on, "
        f"(SELECT COALESCE(SUM(k.quantity), 0) FROM sku k WHERE k.card_id = c.id AND k.finish = s.finish) "
        f"{base} ORDER BY {order} LIMIT :lim OFFSET :off"), p)).all()
    rate = await get_setting(db, "usd_to_mxn")
    items = [{"series": r[0], "card_id": r[1], "name": r[2], "game_id": r[3], "set_code": r[4], "set_name": r[5],
              "number": r[6], "rarity": r[7], "treatment": r[8], "finish": r[9], "slug": r[10], "image": r[11],
              "usd_cents": r[12], "ref_usd_cents": r[13], "change_pct": r[14], "min84_usd_cents": r[15], "max84_usd_cents": r[16],
              "mxn_cents": apply_rate(r[12], rate), "changed_on": _iso(r[17]), "in_stock": r[18]} for r in rows]
    since = (await db.execute(text("SELECT MIN(day) FROM hist.point"))).scalar()
    return {"items": items, "total": total, "page": page, "page_size": PAGE, "window": window, "since": _iso(since)}


@router.get("/stock-watch")
async def stock_watch(window: int = 28, drop_pct: float | None = None, db: AsyncSession = Depends(get_db)):
    """Cards in stock whose market fell more than `price_drop_alert_pct` over the window, with shelf price."""
    if window not in WINDOWS:
        raise HTTPException(422, "window 7|28|84")
    chg, ref = WINDOWS[window]
    drop = drop_pct if drop_pct is not None else float(await get_setting(db, "price_drop_alert_pct"))
    rows = (await db.execute(text(
        f"SELECT k.id, k.code, k.name, k.quantity, k.shelf_price_cents, c.id, s.finish, t.cents, t.{ref}, t.{chg} "
        f"FROM sku k JOIN card c ON c.id = k.card_id JOIN hist.series s ON s.subject_type = 'card' AND s.subject_id = c.id "
        f"AND s.finish = k.finish AND s.source = 'tcgcsv' "
        f"JOIN hist.trend t ON t.series = s.id WHERE k.quantity > 0 AND t.{chg} <= :d ORDER BY t.{chg} ASC"), {"d": -abs(drop)})).all()
    rate = await get_setting(db, "usd_to_mxn")
    return {"window": window, "drop_pct": drop, "items": [
        {"sku_id": r[0], "code": r[1], "name": r[2], "quantity": r[3], "shelf_price_cents": r[4], "card_id": r[5], "finish": r[6],
         "usd_cents": r[7], "ref_usd_cents": r[8], "change_pct": r[9], "mxn_cents": apply_rate(r[7], rate)} for r in rows]}


@router.get("/history/{card_id:path}")
async def card_history(card_id: str, finish: str | None = None, db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(text(
        "SELECT s.id, s.finish, s.source FROM hist.series s WHERE s.subject_id = :c AND (:f IS NULL OR s.finish = :f)"),
        {"c": card_id, "f": finish})).all()
    if not rows:
        raise HTTPException(404, "sin historial")
    rate = await get_setting(db, "usd_to_mxn")
    out = []
    for sid, fin, src in rows:
        pts = (await db.execute(text("SELECT day, cents FROM hist.point WHERE series = :s ORDER BY day"), {"s": sid})).all()
        wks = (await db.execute(text("SELECT week, cents FROM hist.week WHERE series = :s ORDER BY week"), {"s": sid})).all()
        t = (await db.execute(text("SELECT cents, chg7_pct, chg28_pct, chg84_pct, min84_cents, max84_cents, changed_on "
                                   "FROM hist.trend WHERE series = :s"), {"s": sid})).first()
        out.append({"finish": fin, "source": src, "rate": str(rate),
                    "daily": [{"day": _iso(d), "usd_cents": c} for d, c in pts],
                    "weekly": [{"week": _iso(w), "usd_cents": c} for w, c in wks],
                    "trend": dict(zip(("usd_cents", "chg7_pct", "chg28_pct", "chg84_pct", "min84_usd_cents", "max84_usd_cents",
                                       "changed_on"), (*t[:6], _iso(t[6])))) if t else None})
    from app.store_time import today
    return {"card_id": card_id, "window_days": WINDOW_DAYS, "today": today().isoformat(), "series": out}


@router.get("/trends")
async def trends(card_ids: str, db: AsyncSession = Depends(get_db)):
    """4-week change per card + finish, for the badges in staff tables. `card_ids` comma-separated (max 200)."""
    ids = [c for c in card_ids.split(",") if c][:200]
    if not ids:
        return {}
    marks = ",".join(f":c{i}" for i in range(len(ids)))
    rows = (await db.execute(text(
        f"SELECT s.subject_id, s.finish, t.chg7_pct, t.chg28_pct FROM hist.series s JOIN hist.trend t ON t.series = s.id "
        f"JOIN card c ON c.id = s.subject_id WHERE s.subject_id IN ({marks}) "
        f"AND s.source = 'tcgcsv'"),
        {f"c{i}": c for i, c in enumerate(ids)})).all()
    return {f"{c}|{f}": {"chg7_pct": a, "chg28_pct": b} for c, f, a, b in rows}


@router.get("/rarities")
async def rarities(game: str, db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(text("SELECT rarity, COUNT(*) n FROM card WHERE game_id = :g AND rarity IS NOT NULL "
                                  "GROUP BY rarity ORDER BY n DESC"), {"g": game})).all()
    return [r for r, _ in rows]
