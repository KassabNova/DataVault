"""E12 «Voy a ir»: customers mark that they'll come to play; everyone sees how many are coming (counts only, no
names). One mark per customer, day and part of the day; up to 30 days ahead."""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import delete, func, select

from app.models.customer import VisitPlan
from app.store_time import today

PERIODS = {"manana": "Mañana", "tarde": "Tarde", "noche": "Noche"}
DAYS_AHEAD = 30


class VisitError(ValueError):
    pass


def _check(day: str, period: str) -> None:
    if period not in PERIODS:
        raise VisitError("elige mañana, tarde o noche")
    try:
        d = date.fromisoformat(day)
    except ValueError:
        raise VisitError("fecha no válida") from None
    if not today() <= d <= today() + timedelta(days=DAYS_AHEAD):
        raise VisitError(f"elige un día de hoy a {DAYS_AHEAD} días")


async def mark(db, customer_id: int, day: str, period: str) -> None:
    _check(day, period)
    exists = (await db.execute(select(VisitPlan.id).where(VisitPlan.customer_id == customer_id, VisitPlan.day == day,
                                                          VisitPlan.period == period))).scalar()
    if exists is None:
        db.add(VisitPlan(customer_id=customer_id, day=day, period=period))
        await db.flush()


async def unmark(db, customer_id: int, day: str, period: str) -> None:
    await db.execute(delete(VisitPlan).where(VisitPlan.customer_id == customer_id, VisitPlan.day == day,
                                             VisitPlan.period == period))


async def week(db, customer_id: int | None = None, days: int = 14) -> dict:
    """Counts per day and part of the day from today, plus the customer's own marks."""
    start = today()
    keys = [(start + timedelta(days=i)).isoformat() for i in range(days)]
    rows = (await db.execute(select(VisitPlan.day, VisitPlan.period, func.count()).where(
        VisitPlan.day >= keys[0], VisitPlan.day <= keys[-1]).group_by(VisitPlan.day, VisitPlan.period))).all()
    counts = {(d, p): n for d, p, n in rows}
    mine = set()
    if customer_id:
        mine = {(d, p) for d, p in (await db.execute(select(VisitPlan.day, VisitPlan.period).where(
            VisitPlan.customer_id == customer_id, VisitPlan.day >= keys[0]))).all()}
    return {"periods": [{"id": k, "label": v} for k, v in PERIODS.items()],
            "days": [{"day": d, "slots": [{"period": p, "count": counts.get((d, p), 0), "mine": (d, p) in mine}
                                          for p in PERIODS]} for d in keys]}
