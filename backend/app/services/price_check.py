"""Suggested vs shelf price (Productos column, nightly check, Dashboard card)."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.sku import PriceAlert, Sku
from app.services import skus as svc
from app.settings_registry import get_setting


async def check(db: AsyncSession, skus: list[Sku], alert_pct: int | None = None) -> list[dict]:
    alert = alert_pct if alert_pct is not None else int(await get_setting(db, "price_alert_pct"))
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
            row["flag"] = "up" if diff > alert else "down" if diff < -alert else None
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
