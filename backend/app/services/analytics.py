"""E23 sales analytics (owner only: costs and margins). Builds on `reports.sales_report` (E1) and adds channel and top
products, dead stock, stock value over time, buylist turnover, customers and period comparisons.

All amounts in cents; days are store-local. Every table has a CSV twin (`to_csv`).
"""
from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import func, select, text

from app.models.game import Game
from app.models.sale import Sale
from app.models.sku import SaleLine, Sku, SkuCategory
from app.store_time import day_bounds_utc, today


def _range(start: date, end: date):
    return day_bounds_utc(start)[0], day_bounds_utc(end)[1]


async def channels_and_top(db, start: date, end: date, limit: int = 20) -> dict:
    lo, hi = _range(start, end)
    rows = (await db.execute(
        select(Sale.order_id.is_not(None), SaleLine.sku_id, SaleLine.description, SaleLine.category_id, SaleLine.game_id,
               SaleLine.card_id, SaleLine.quantity, SaleLine.total_cents, SaleLine.net_cents, SaleLine.unit_cost_cents)
        .join(Sale, Sale.id == SaleLine.sale_id)
        .where(Sale.status == "completed", Sale.created_at >= lo, Sale.created_at < hi))).all()
    ch = {"tienda": defaultdict(int), "en_linea": defaultdict(int)}
    top: dict = {}
    tickets = {"tienda": set(), "en_linea": set()}
    for online, sku_id, desc, cat, game, card, qty, total, net, cost in rows:
        b = ch["en_linea" if online else "tienda"]
        b["units"] += qty
        b["total_cents"] += total
        b["net_cents"] += net
        if cost is not None:
            b["cost_cents"] += cost * qty
            b["costed_net_cents"] += net
        t = top.setdefault(sku_id or desc, {"sku_id": sku_id, "name": desc, "category_id": cat, "game_id": game,
                                            "card_id": card, "units": 0, "total_cents": 0, "margin_cents": None})
        t["units"] += qty
        t["total_cents"] += total
        if cost is not None:
            t["margin_cents"] = (t["margin_cents"] or 0) + net - cost * qty
    n = dict((await db.execute(
        select(Sale.order_id.is_not(None), func.count()).where(Sale.status == "completed", Sale.created_at >= lo,
                                                               Sale.created_at < hi).group_by(Sale.order_id.is_not(None)))).all())
    out = {}
    for k, b in ch.items():
        m = b["costed_net_cents"] - b["cost_cents"]
        out[k] = {"tickets": n.get(k == "en_linea", 0), "units": b["units"], "total_cents": b["total_cents"],
                  "net_cents": b["net_cents"], "margin_cents": m,
                  "margin_pct": round(100 * m / b["costed_net_cents"], 1) if b["costed_net_cents"] > 0 else None}
    games, cats = await _names(db)
    for t in top.values():
        t["game_name"], t["category_name"] = games.get(t["game_id"]), cats.get(t["category_id"], t["category_id"])
    items = sorted(top.values(), key=lambda x: -x["total_cents"])
    return {"from": start.isoformat(), "to": end.isoformat(), "channels": out,
            "top_products": [i for i in items if i["category_id"] != "single"][:limit],
            "top_cards": [i for i in items if i["category_id"] == "single"][:limit]}


async def dead_stock(db, days: int = 90, game: str | None = None, category: str | None = None, limit: int = 500) -> dict:
    """SKUs in stock with no sale for `days`+ days (or never sold since they arrived)."""
    cut = datetime.utcnow() - timedelta(days=days)
    last_sale = (select(SaleLine.sku_id.label("sku_id"), func.max(Sale.created_at).label("at"))
                 .join(Sale, Sale.id == SaleLine.sale_id).where(Sale.status == "completed")
                 .group_by(SaleLine.sku_id).subquery())
    q = (select(Sku, last_sale.c.at).outerjoin(last_sale, last_sale.c.sku_id == Sku.id)
         .where(Sku.quantity > 0, Sku.active.is_(True), Sku.category_id.not_in(("service", "event")),
                func.coalesce(last_sale.c.at, Sku.created_at) < cut))
    if game:
        q = q.where(Sku.game_id == game)
    if category:
        q = q.where(Sku.category_id == category)
    rows = (await db.execute(q)).all()
    games, cats = await _names(db)
    now = datetime.utcnow()
    items = []
    for s, at in rows:
        since = at or s.created_at
        items.append({"sku_id": s.id, "code": s.code, "name": s.name, "category_id": s.category_id, "game_id": s.game_id,
                      "category_name": cats.get(s.category_id, s.category_id), "game_name": games.get(s.game_id),
                      "quantity": s.quantity, "days": (now - since).days, "last_sale": at.date().isoformat() if at else None,
                      "cost_cents": (s.cost_cents or 0) * s.quantity if s.cost_cents is not None else None,
                      "shelf_cents": (s.shelf_price_cents or 0) * s.quantity})
    items.sort(key=lambda x: (-(x["shelf_cents"] or 0), -x["days"]))
    return {"days": days, "count": len(items), "units": sum(i["quantity"] for i in items),
            "cost_cents": sum(i["cost_cents"] or 0 for i in items), "shelf_cents": sum(i["shelf_cents"] for i in items),
            "items": items[:limit]}


STOCK_VALUE_SQL = text(
    "SELECT COALESCE(game_id, ''), category_id, SUM(quantity), SUM(quantity * COALESCE(cost_cents, 0)), "
    "SUM(CASE WHEN cost_cents IS NULL THEN quantity ELSE 0 END), SUM(quantity * COALESCE(shelf_price_cents, 0)) "
    "FROM sku WHERE quantity > 0 AND active = 1 AND category_id NOT IN ('service', 'event') GROUP BY 1, 2")


async def snapshot_stock_value(db, day: date | None = None) -> int:
    day = day or today()
    rows = (await db.execute(STOCK_VALUE_SQL)).all()
    await db.execute(text("DELETE FROM stock_value_daily WHERE day = :d"), {"d": day.isoformat()})
    for g, cat, units, cost, uncosted, shelf in rows:
        await db.execute(text("INSERT INTO stock_value_daily (day, game_id, category_id, units, cost_cents, uncosted_units, "
                              "shelf_cents) VALUES (:d, :g, :c, :u, :co, :un, :s)"),
                         {"d": day.isoformat(), "g": g, "c": cat, "u": units, "co": cost, "un": uncosted, "s": shelf})
    return len(rows)


async def stock_value(db, days: int = 90, game: str | None = None) -> dict:
    since = (today() - timedelta(days=days)).isoformat()
    f = " AND game_id = :g" if game else ""
    series = [{"day": d, "units": u, "cost_cents": c, "shelf_cents": s} for d, u, c, s in (await db.execute(text(
        f"SELECT day, SUM(units), SUM(cost_cents), SUM(shelf_cents) FROM stock_value_daily WHERE day >= :s{f} "
        f"GROUP BY day ORDER BY day"), {"s": since, "g": game})).all()]
    games, cats = await _names(db)
    now = [{"game_id": g or None, "category_id": c, "game_name": games.get(g) if g else None,
            "category_name": cats.get(c, c), "units": u, "cost_cents": co, "uncosted_units": un, "shelf_cents": s}
           for g, c, u, co, un, s in (await db.execute(STOCK_VALUE_SQL)).all() if not game or g == game]
    return {"series": series, "now": sorted(now, key=lambda r: -r["shelf_cents"]),
            "total": {k: sum(r[k] for r in now) for k in ("units", "cost_cents", "uncosted_units", "shelf_cents")}}


async def buylist_turnover(db, start: date, end: date) -> dict:
    """Cards bought in the period: paid (cash / credit), how many sold again since, at what margin, how fast."""
    lo, hi = _range(start, end)
    trades = (await db.execute(text(
        "SELECT id, payout_method, total_payout_cents, accepted_at FROM trade_in WHERE status = 'accepted' "
        "AND accepted_at >= :lo AND accepted_at < :hi"), {"lo": lo, "hi": hi})).all()
    paid = defaultdict(int)
    for _, m, total, _ in trades:
        paid[m] += total or 0
    lines = (await db.execute(text(
        "SELECT i.sku_id, i.quantity, i.offered_price_cents, t.accepted_at, i.card_id FROM trade_in_item i "
        "JOIN trade_in t ON t.id = i.trade_in_id WHERE t.status = 'accepted' AND t.accepted_at >= :lo "
        "AND t.accepted_at < :hi AND i.sku_id IS NOT NULL"), {"lo": lo, "hi": hi})).all()
    bought = sum(q for _, q, _, _, _ in lines)
    sold = revenue = cost = 0
    delays = []
    for sku_id, qty, price, at, _card in lines:
        sales = (await db.execute(text(
            "SELECT l.quantity, l.net_cents, s.created_at FROM sale_line l JOIN sale s ON s.id = l.sale_id "
            "WHERE l.sku_id = :k AND s.status = 'completed' AND s.created_at >= :at ORDER BY s.created_at"),
            {"k": sku_id, "at": at})).all()
        left = qty
        for q, net, when in sales:
            if left <= 0:
                break
            take = min(q, left)
            left -= take
            sold += take
            revenue += net * take // q
            cost += price * take
            delays.append((datetime.fromisoformat(str(when)) - datetime.fromisoformat(str(at))).days)
    return {"from": start.isoformat(), "to": end.isoformat(), "trade_ins": len(trades), "units_bought": bought,
            "paid_by_method_cents": dict(paid), "units_sold_again": sold,
            "sold_pct": round(100 * sold / bought, 1) if bought else None,
            "revenue_net_cents": revenue, "cost_cents": cost, "profit_cents": revenue - cost,
            "avg_days_to_sell": round(sum(delays) / len(delays), 1) if delays else None}


async def customers(db, start: date, end: date, limit: int = 20) -> dict:
    lo, hi = _range(start, end)
    rows = (await db.execute(text(
        "SELECT s.customer_id, COUNT(*), SUM(s.total_cents), "
        " (SELECT MIN(s2.created_at) FROM sale s2 WHERE s2.customer_id = s.customer_id AND s2.status = 'completed') "
        "FROM sale s WHERE s.status = 'completed' AND s.created_at >= :lo AND s.created_at < :hi GROUP BY s.customer_id"),
        {"lo": lo, "hi": hi})).all()
    anon = next((r for r in rows if r[0] is None), None)
    known = [r for r in rows if r[0] is not None]
    new = [r for r in known if r[3] and datetime.fromisoformat(str(r[3])) >= lo]
    names = dict((await db.execute(text("SELECT id, name FROM customer WHERE id IN (%s)" % ",".join(str(r[0]) for r in known))
                                   )).all()) if known else {}
    top = sorted(known, key=lambda r: -(r[2] or 0))[:limit]
    from app.services import liability
    return {"from": start.isoformat(), "to": end.isoformat(),
            "with_account": {"customers": len(known), "tickets": sum(r[1] for r in known), "total_cents": sum(r[2] or 0 for r in known)},
            "anonymous": {"tickets": anon[1] if anon else 0, "total_cents": (anon[2] or 0) if anon else 0},
            "new_customers": len(new), "returning_customers": len(known) - len(new),
            "top": [{"customer_id": r[0], "name": names.get(r[0]), "tickets": r[1], "total_cents": r[2] or 0} for r in top],
            "liability": await liability.totals(db)}


async def compare(db) -> dict:
    """This day vs the same weekday last week, and this week (Mon–today) vs the same days last week."""
    from app.services.reports import sales_report
    t = today()
    monday = t - timedelta(days=t.weekday())

    async def pick(a, b):
        r = await sales_report(db, a, b)
        return {"total_cents": r["net_total_cents"], "tickets": r["sales_count"], "average_ticket_cents": r["average_ticket_cents"],
                "margin_cents": r["margin"]["margin_cents"], "margin_pct": r["margin"]["margin_pct"]}
    return {"today": {"now": await pick(t, t), "before": await pick(t - timedelta(days=7), t - timedelta(days=7)),
                      "label": "hoy vs. el mismo día de la semana pasada"},
            "week": {"now": await pick(monday, t), "before": await pick(monday - timedelta(days=7), t - timedelta(days=7)),
                     "label": "esta semana vs. los mismos días de la semana pasada"}}


def to_csv(rows: list[dict], columns: list[str]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(columns)
    for r in rows:
        w.writerow([(f"{r[c] / 100:.2f}" if c.endswith("_cents") and r.get(c) is not None else r.get(c, "")) for c in columns])
    return buf.getvalue()


async def category_names(db) -> dict:
    return dict((await db.execute(select(SkuCategory.id, SkuCategory.name))).all())


async def _names(db) -> tuple[dict, dict]:
    """Display names for game and category ids, so tables and CSVs don't show raw ids."""
    return dict((await db.execute(select(Game.id, Game.name))).all()), await category_names(db)
