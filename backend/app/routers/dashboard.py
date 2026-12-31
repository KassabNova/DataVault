from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.store_time import day_bounds_utc, today as store_today
from app.database import get_db
from app.models.card import Card
from app.models.sku import Sku
from app.models.sale import Sale

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


async def _events_today(db) -> dict:
    from app.services import daily_summary
    return await daily_summary.today_events(db)


async def _images_alert(db) -> dict | None:
    from app.images import status
    return await status.alert(db)


async def _visits_today(db) -> list[dict]:
    """E12: how many customers said they'd come today, per part of the day."""
    from app.services import visits
    return (await visits.week(db, None, 1))["days"][0]["slots"]


async def _binder_counts(db) -> dict:
    from app.services import locations
    r = await locations.binder_report(db)
    return {k: sum(i["qty"] for i in v) for k, v in r.items() if isinstance(v, list)}


@router.get("")
async def get_dashboard(db: AsyncSession = Depends(get_db)):
    tracked = (Sku.tracked.is_(True), Sku.active.is_(True))
    inv = (await db.execute(select(func.count(Sku.id), func.coalesce(func.sum(Sku.quantity), 0),
                                   func.coalesce(func.sum(Sku.shelf_price_cents * Sku.quantity), 0))
                            .where(*tracked, Sku.quantity > 0))).one()
    groups = {"single": "singles", "sealed": "sealed"}
    by_cat = (await db.execute(select(Sku.category_id, func.count(Sku.id), func.coalesce(func.sum(Sku.quantity), 0),
                                      func.coalesce(func.sum(Sku.shelf_price_cents * Sku.quantity), 0),
                                      func.coalesce(func.sum(func.coalesce(Sku.cost_cents, 0) * Sku.quantity), 0))
                               .where(*tracked, Sku.quantity > 0).group_by(Sku.category_id))).all()
    breakdown = {k: {"skus": 0, "units": 0, "value_cents": 0, "cost_cents": 0} for k in ("singles", "sealed", "other")}
    for cat, n, units, value, cost in by_cat:
        b = breakdown[groups.get(cat, "other")]
        b["skus"] += n; b["units"] += units; b["value_cents"] += value; b["cost_cents"] += cost
    low_stock = (await db.execute(select(func.count(Sku.id)).where(
        *tracked, Sku.low_stock_threshold.is_not(None), Sku.quantity <= Sku.low_stock_threshold))).scalar()
    low_rows = (await db.execute(select(Sku).where(
        *tracked, Sku.low_stock_threshold.is_not(None), Sku.quantity <= Sku.low_stock_threshold)
        .order_by(Sku.quantity, Sku.name).limit(20))).scalars().all()
    catalog_count = (await db.execute(select(func.count(Card.id)).where(Card.delisted_at.is_(None)))).scalar() or 0
    by_game = (await db.execute(select(Card.game_id, func.count(Card.id)).where(Card.delisted_at.is_(None))
                                .group_by(Card.game_id))).all()
    start, _ = day_bounds_utc(store_today())
    done = Sale.status == "completed"
    today = (await db.execute(select(func.count(Sale.id), func.coalesce(func.sum(Sale.total_cents), 0))
                              .where(done, Sale.created_at >= start))).one()
    all_time = (await db.execute(select(func.count(Sale.id), func.coalesce(func.sum(Sale.total_cents), 0))
                                 .where(done))).one()
    from app.services import price_check
    return {
        "prices": await price_check.summary(db),
        "binders": await _binder_counts(db),
        "events_today": await _events_today(db),
        "visits_today": await _visits_today(db),
        "images": await _images_alert(db),
        "inventory": {"total_items": inv[0], "total_cards": inv[1], "estimated_value": inv[2] / 100,
                      "estimated_value_cents": inv[2], "low_stock_count": low_stock, "breakdown": breakdown,
                      "low_stock": [{"id": k.id, "code": k.code, "name": k.name, "quantity": k.quantity,
                                     "threshold": k.low_stock_threshold} for k in low_rows]},
        "catalog": {"total_cards": catalog_count, "by_game": {g: n for g, n in by_game}},
        "sales": {"today_count": today[0], "today_revenue": today[1] / 100, "today_revenue_cents": today[1],
                  "all_time_count": all_time[0], "all_time_revenue": all_time[1] / 100,
                  "all_time_revenue_cents": all_time[1]},
    }
