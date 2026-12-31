"""E4 R12: popular cards.

Signals (no market sales volume is available, see the R12 open question):
- (b) the store's own: units sold in the last 30 days (POS and online pickups, voided tickets excluded) and card
  detail views in the last 30 days (shop card page, kiosk lookups), counted per day in `card_view_day`;
- (c) market movement: on how many of the last 14 market-data days the market price moved by at least 2 %
  (cards whose price keeps moving are being traded). Folded in one data day at a time into a 14-bit mask, so no
  archive needs to be re-read.

score = 10 × units sold + 1 × views + 3 × days moved. Weights favour what actually sells here."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from sqlalchemy import func, select, text

from app.models.card import CardPopularity, CardViewDay

W_SALES, W_VIEWS, W_MOVES = 10, 1, 3
MOVE_MIN_PCT = 2
MASK = (1 << 14) - 1
BOT = re.compile(r"bot|crawl|spider|slurp|preview|facebookexternalhit|whatsapp", re.I)

SIGNALS_NOTE = ("Populares según las ventas y las vistas en Sector Seven (30 días) y cuántos días se movió el precio "
                "de mercado (últimos 14).")


async def count_view(db, card_id: str, user_agent: str | None = None) -> None:
    """One view of a card's detail; bots and link previews don't count. Caller commits."""
    if user_agent and BOT.search(user_agent):
        return
    await db.execute(text("INSERT INTO card_view_day (card_id, day, views) VALUES (:c, :d, 1) "
                          "ON CONFLICT (card_id, day) DO UPDATE SET views = views + 1"),
                     {"c": card_id, "d": datetime.utcnow().date().isoformat()})


def _days_between(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


async def run(db, today: date | None = None, batch: int = 2000) -> dict:
    """Recompute every card's score. Caller commits."""
    today = today or datetime.utcnow().date()
    since30 = (today - timedelta(days=30)).isoformat()
    # (c) market movement per card on its latest data day: any finish/source moving >= 2 %
    moved: dict[str, tuple[str, bool]] = {}
    for cid, dd, mk, prev in (await db.execute(text(
            "SELECT p.subject_id, p.data_date, p.market_cents, p.prev_market_cents FROM current_price p "
            "WHERE p.subject_type = 'card' AND p.market_cents IS NOT NULL AND p.data_date IS NOT NULL"))).all():
        m = bool(prev) and abs(mk - prev) * 100 >= MOVE_MIN_PCT * prev
        old = moved.get(cid)
        if old is None or dd > old[0]:
            moved[cid] = (dd, m)
        elif dd == old[0] and m:
            moved[cid] = (dd, True)
    sales = dict((await db.execute(text(
        "SELECT l.card_id, SUM(l.quantity) FROM sale_line l JOIN sale s ON s.id = l.sale_id "
        "WHERE l.card_id IS NOT NULL AND s.status = 'completed' AND s.created_at >= :t GROUP BY l.card_id"),
        {"t": since30})).all())
    views = dict((await db.execute(select(CardViewDay.card_id, func.sum(CardViewDay.views))
                                   .where(CardViewDay.day >= since30).group_by(CardViewDay.card_id))).all())
    current = {r.card_id: r for r in (await db.execute(select(CardPopularity))).scalars()}
    games = dict((await db.execute(text("SELECT id, game_id FROM card"))).all())
    rows, out = [], {"cards": 0, "with_score": 0, "moved_today": 0}
    for cid in set(moved) | set(sales) | set(views) | set(current):
        game = games.get(cid)
        if game is None:
            continue
        pop = current.get(cid)
        mask, dd = (pop.moves_mask, pop.data_date) if pop else (0, None)
        if cid in moved:
            new_dd, m = moved[cid]
            if dd is None or new_dd > dd:
                shift = min(14, _days_between(dd, new_dd)) if dd else 1
                mask = ((mask << shift) | int(m)) & MASK
                dd = new_dd
                out["moved_today"] += int(m)
        moves = bin(mask).count("1")
        s, v = int(sales.get(cid) or 0), int(views.get(cid) or 0)
        score = W_SALES * s + W_VIEWS * v + W_MOVES * moves
        rows.append({"card_id": cid, "game_id": game, "date": today.isoformat(), "score": score, "sales": s,
                     "views": v, "moves": moves, "mask": mask, "dd": dd})
        out["cards"] += 1
        out["with_score"] += score > 0
    upsert = text("INSERT INTO card_popularity (card_id, game_id, date, score, sales_30d, views_30d, moves_14d, moves_mask, data_date) "
                  "VALUES (:card_id, :game_id, :date, :score, :sales, :views, :moves, :mask, :dd) "
                  "ON CONFLICT (card_id) DO UPDATE SET game_id = excluded.game_id, date = excluded.date, score = excluded.score, "
                  "sales_30d = excluded.sales_30d, views_30d = excluded.views_30d, moves_14d = excluded.moves_14d, "
                  "moves_mask = excluded.moves_mask, data_date = excluded.data_date")
    for i in range(0, len(rows), batch):
        await db.execute(upsert, rows[i:i + batch])
    await db.execute(text("DELETE FROM card_view_day WHERE day < :d"), {"d": (today - timedelta(days=60)).isoformat()})
    return out


async def note(db, game_id: str | None = None) -> dict:
    """What the ranking is based on, for the UI (R12.4)."""
    from sqlalchemy import case
    q = select(func.max(CardPopularity.date), func.sum(case((CardPopularity.score > 0, 1), else_=0)))
    if game_id:
        q = q.where(CardPopularity.game_id == game_id)
    last, n = (await db.execute(q)).one()
    n = int(n or 0)
    return {"text": SIGNALS_NOTE, "computed_on": last, "cards_with_score": n}
