"""Suggested vs shelf price (Productos column, nightly check, Dashboard card)."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.sku import PriceAlert, Sku
from app.services import skus as svc
from app.settings_registry import get_setting


async def check(db: AsyncSession, skus: list[Sku], alert_pct: int | None = None) -> list[dict]:
    """Flag = suggested price past `price_alert_pct` AND `price_alert_min_cents` from the shelf price (E4 R9.2)."""
    alert = alert_pct if alert_pct is not None else int(await get_setting(db, "price_alert_pct"))
    min_cents = int(await get_setting(db, "price_alert_min_cents"))
    rows = []
    for s in skus:
        try:
            sug = await svc.price_suggestion(db, s)
        except svc.SkuError:
            sug = {"available": False}
        market = sug.get("market") or {}
        row = {"id": s.id, "current_cents": s.shelf_price_cents, "available": sug.get("available", False),
               "suggested_cents": sug.get("shelf_price_cents"), "basis": sug.get("basis"),
               "market_usd_cents": market.get("usd_cents"), "stale": bool(market.get("stale")), "diff_pct": None, "flag": None}
        if row["available"] and s.shelf_price_cents:
            diff = (row["suggested_cents"] - s.shelf_price_cents) * 100 / s.shelf_price_cents
            row["diff_pct"] = round(diff, 1)
            big = abs(row["suggested_cents"] - s.shelf_price_cents) >= min_cents
            row["flag"] = None if not big else "up" if diff > alert else "down" if diff < -alert else None
        elif row["available"]:
            row["flag"] = "no_price"
        rows.append(row)
    return rows


async def run_nightly(db: AsyncSession) -> dict:
    """Check every active SKU that is in stock (or untracked) and keep only the flagged ones."""
    alert = int(await get_setting(db, "price_alert_pct"))
    skus = (await db.execute(select(Sku).where(Sku.active.is_(True), or_(Sku.quantity > 0, Sku.tracked.is_(False)))
                             .order_by(Sku.id))).scalars().all()
    now = datetime.utcnow()
    await db.execute(delete(PriceAlert))
    counts = {"checked": len(skus), "up": 0, "down": 0, "no_price": 0}
    for r in await check(db, list(skus), alert):
        if r["flag"]:
            counts[r["flag"]] += 1
            db.add(PriceAlert(sku_id=r["id"], current_cents=r["current_cents"], suggested_cents=r["suggested_cents"],
                              diff_pct=r["diff_pct"], flag=r["flag"], checked_at=now))
    await db.flush()
    return counts


async def summary(db: AsyncSession, limit: int = 10) -> dict:
    rows = (await db.execute(select(PriceAlert, Sku).join(Sku, Sku.id == PriceAlert.sku_id))).all()
    rows.sort(key=lambda x: -abs(x[0].diff_pct or 0))
    last = max((a.checked_at for a, _ in rows), default=None)
    return {
        "count": len(rows), "up": sum(a.flag == "up" for a, _ in rows), "down": sum(a.flag == "down" for a, _ in rows),
        "no_price": sum(a.flag == "no_price" for a, _ in rows), "checked_at": last.isoformat() if last else None,
        "alert_pct": int(await get_setting(db, "price_alert_pct")),
        "top": [{"id": s.id, "code": s.code, "name": s.name, "current_cents": a.current_cents, "suggested_cents": a.suggested_cents,
                 "diff_pct": a.diff_pct, "flag": a.flag} for a, s in rows[:limit]],
    }


async def refresh_one(db: AsyncSession, sku: Sku) -> None:
    """After a price or pricing change: update this SKU's Dashboard row now instead of waiting for the night."""
    row = await db.get(PriceAlert, sku.id)
    r = (await check(db, [sku]))[0]
    if not r["flag"] or not sku.active:
        if row is not None:
            await db.delete(row)
        return
    if row is None:
        row = PriceAlert(sku_id=sku.id)
        db.add(row)
    row.current_cents, row.suggested_cents, row.diff_pct, row.flag = r["current_cents"], r["suggested_cents"], r["diff_pct"], r["flag"]
    row.checked_at = datetime.utcnow()


async def rate_impact(db: AsyncSession, new_rate) -> dict:
    """What a new exchange rate would do (E4 R5.3), before saving it. Market-based prices scale with the rate,
    so suggestions and binder levels are scaled from today's numbers (approximate: rounding is ignored)."""
    from decimal import Decimal
    old = Decimal(str(await get_setting(db, "usd_to_mxn")))
    new = Decimal(str(new_rate))
    ratio = new / old
    alert = int(await get_setting(db, "price_alert_pct"))
    skus = (await db.execute(select(Sku).where(Sku.active.is_(True), Sku.quantity > 0).order_by(Sku.id))).scalars().all()
    rows = [r for r in await check(db, skus, alert) if r["available"] and r["current_cents"]]
    now_flag = sum(1 for r in rows if r["flag"] in ("up", "down"))
    later_flag = 0
    for r in rows:
        diff = (float(r["suggested_cents"] * ratio) - r["current_cents"]) * 100 / r["current_cents"]
        later_flag += diff > alert or diff < -alert
    special, super_ = int(await get_setting(db, "binder_special_cents")), int(await get_setting(db, "binder_super_cents"))
    tier = lambda c: "super" if c >= super_ else "special" if c >= special else None  # noqa: E731
    moves = 0
    for s in skus:
        if s.category_id != "single":
            continue
        try:
            sug = await svc.price_suggestion(db, s, basis="market")
        except svc.SkuError:
            continue
        if sug.get("available") and tier(sug["base_mxn_cents"]) != tier(int(sug["base_mxn_cents"] * ratio)):
            moves += s.quantity
    return {"old_rate": str(old), "new_rate": str(new), "change_pct": round(float((ratio - 1) * 100), 1),
            "priced_skus": len(rows), "flagged_now": now_flag, "flagged_after": later_flag, "binder_level_changes": moves,
            "example_10_usd_mxn_cents": int(1000 * new)}


# --- E4 task 12: repricing page --------------------------------------------------------------------------------

async def review(db: AsyncSession, flag: str | None = None, q: str | None = None, game: str | None = None) -> dict:
    """The flagged SKUs with what staff needs to decide: old and new price, difference, market change since the
    previous market data day, stock. Prices change only when staff accepts (R9.3)."""
    from app.models.game import Game
    from app.pricing.effective import price_dicts
    query = select(PriceAlert, Sku).join(Sku, Sku.id == PriceAlert.sku_id).where(PriceAlert.flag.in_(("up", "down")))
    if flag in ("up", "down"):
        query = query.where(PriceAlert.flag == flag)
    if game:
        query = query.where(Sku.game_id == game)
    for word in (q or "").split():
        query = query.where(Sku.name.ilike(f"%{word}%"))
    rows = (await db.execute(query)).all()
    rows.sort(key=lambda x: -abs((x[0].suggested_cents or 0) - (x[0].current_cents or 0)))
    scry = {g for (g,) in (await db.execute(select(Game.id).where(Game.price_source == "scryfall"))).all()}
    cards = [s.card_id for _, s in rows if s.card_id]
    prods = [s.catalog_product_id for _, s in rows if s.catalog_product_id and not s.card_id]
    cp = await price_dicts(db, "card", cards, prefer_scryfall_for={s.card_id for _, s in rows if s.card_id and s.game_id in scry})
    pp = await price_dicts(db, "product", prods)
    from app.models.card import Card
    from app.models.game import CardSet
    card_rows = {c.id: (c, cs) for c, cs in (await db.execute(
        select(Card, CardSet).join(CardSet, CardSet.id == Card.set_id).where(Card.id.in_(cards)))).all()} if cards else {}
    out = []
    for a, s in rows:
        prices = cp.get(s.card_id, []) if s.card_id else pp.get(s.catalog_product_id, [])
        c, cs = card_rows.get(s.card_id, (None, None))
        eff = next((p for p in prices if p["finish"] == (s.finish or "normal")), None) or (prices[0] if prices and not s.card_id else None)
        out.append({"id": s.id, "code": s.code, "name": s.name, "game_id": s.game_id, "category_id": s.category_id,
                    "condition": s.condition, "finish": s.finish, "language": s.language, "card_id": s.card_id,
                    "quantity": s.quantity, "current_cents": a.current_cents, "suggested_cents": a.suggested_cents,
                    "diff_cents": a.suggested_cents - (a.current_cents or 0), "diff_pct": a.diff_pct, "flag": a.flag,
                    "market_change_pct": eff.get("change_pct") if eff else None,
                    "market_mxn_cents": eff.get("mxn_cents") if eff else None,
                    "market_usd_cents": eff.get("usd_cents") if eff else None,
                    # which printing: two SKUs of one card name differ by set, number and treatment
                    "set_code": cs.code if cs else None, "set_name": cs.name if cs else None,
                    "collector_number": c.collector_number if c else None, "treatment": c.treatment if c else None,
                    "image_url": (c.local_thumb or c.image_url_small) if c else None, "slug": c.slug if c else None})
    last = max((a.checked_at for a, _ in rows), default=None)
    return {"rows": out, "count": len(out), "checked_at": last.isoformat() if last else None,
            "alert_pct": int(await get_setting(db, "price_alert_pct")),
            "alert_min_cents": int(await get_setting(db, "price_alert_min_cents"))}


async def accept(db: AsyncSession, sku_ids: list[int], actor=None) -> dict:
    """Set each SKU's shelf price to the suggestion staff saw (the stored one), log every change, drop the row.
    A SKU whose price was changed by hand since the check is skipped, so nobody overwrites a newer decision."""
    from app.services.audit import log_action
    rows = (await db.execute(select(PriceAlert, Sku).join(Sku, Sku.id == PriceAlert.sku_id)
                             .where(PriceAlert.sku_id.in_(sku_ids)))).all() if sku_ids else []
    done, skipped = 0, 0
    for a, s in rows:
        if a.flag not in ("up", "down") or s.shelf_price_cents != a.current_cents:
            skipped += 1
            continue
        old = s.shelf_price_cents
        s.shelf_price_cents = a.suggested_cents
        await log_action(db, "sku", s.id, "reprice", {"shelf_price_cents": [old, a.suggested_cents],
                                                       "diff_pct": a.diff_pct, "source": "repricing"}, actor=actor)
        await db.delete(a)
        done += 1
    await db.flush()
    return {"updated": done, "skipped": skipped + len(set(sku_ids) - {a.sku_id for a, _ in rows})}


async def dismiss(db: AsyncSession, sku_ids: list[int]) -> int:
    """Hide until the next nightly check (which puts it back if it's still off)."""
    res = await db.execute(delete(PriceAlert).where(PriceAlert.sku_id.in_(sku_ids)))
    return res.rowcount or 0
