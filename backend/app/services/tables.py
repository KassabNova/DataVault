"""E12 R2: table reservations. Owner decisions (2027-01-01): open to everyone, a heads-up (no table guaranteed, no
capacity check), held 15 minutes, all tables the same, linked to the ludoteca visit for play metrics."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from sqlalchemy import func, select

from app.models.library import LibraryLoan, LibraryVisit, TableReservation
from app.settings_registry import get_setting
from app.store_time import store_tz, today

DAYS_AHEAD = 30
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class TableError(ValueError):
    pass


def _start_utc(r: TableReservation) -> datetime:
    from datetime import timezone
    h, m = (int(x) for x in r.start_time.split(":"))
    local = datetime(r.day.year, r.day.month, r.day.day, h, m, tzinfo=store_tz())
    return local.astimezone(timezone.utc).replace(tzinfo=None)


async def expire(db, now: datetime | None = None) -> int:
    """Booked reservations past start + hold minutes become no_show. Caller commits."""
    now = now or datetime.utcnow()
    hold = timedelta(minutes=int(await get_setting(db, "table_hold_minutes")))
    n = 0
    for r in (await db.execute(select(TableReservation).where(TableReservation.status == "booked",
                                                              TableReservation.day <= today()))).scalars():
        if _start_utc(r) + hold < now:
            r.status = "no_show"
            n += 1
    return n


async def book(db, customer_id: int, day: str, start_time: str, hours: float, people: int, note: str | None) -> TableReservation:
    try:
        d = date.fromisoformat(day)
    except ValueError:
        raise TableError("fecha no válida") from None
    if not today() <= d <= today() + timedelta(days=DAYS_AHEAD):
        raise TableError(f"elige un día de hoy a {DAYS_AHEAD} días")
    if not TIME_RE.match(start_time or ""):
        raise TableError("hora no válida")
    if not 0.5 <= hours <= 12 or not 1 <= people <= 30:
        raise TableError("revisa las horas y las personas")
    r = TableReservation(customer_id=customer_id, day=d, start_time=start_time, hours=hours, people=people,
                         note=(note or "").strip()[:200] or None)
    if _start_utc(r) < datetime.utcnow() - timedelta(minutes=5):
        raise TableError("esa hora ya pasó")
    same = (await db.execute(select(TableReservation).where(TableReservation.customer_id == customer_id, TableReservation.day == d,
                                                            TableReservation.start_time == start_time,
                                                            TableReservation.status == "booked"))).scalar_one_or_none()
    if same:
        same.hours, same.people, same.note = r.hours, r.people, r.note
        return same
    db.add(r)
    await db.flush()
    return r


async def arrive(db, reservation_id: int, table_label: str | None = None) -> TableReservation:
    """The group arrived: link today's open visit of that customer, or open one."""
    r = await db.get(TableReservation, reservation_id)
    if r is None or r.status in ("cancelled",):
        raise TableError("reserva no encontrada")
    if r.visit_id is None:
        v = (await db.execute(select(LibraryVisit).where(LibraryVisit.customer_id == r.customer_id, LibraryVisit.date == today(),
                                                         LibraryVisit.closed_at.is_(None)))).scalars().first()
        if v is None:
            v = LibraryVisit(date=today(), opened_at=datetime.utcnow(), people=r.people, customer_id=r.customer_id,
                             table_label=table_label, notes=f"Reserva #{r.id}" + (f": {r.note}" if r.note else ""))
            db.add(v)
            await db.flush()
        r.visit_id = v.id
    r.status, r.arrived_at = "arrived", r.arrived_at or datetime.utcnow()
    return r


def to_dict(r: TableReservation, name: str | None = None) -> dict:
    return {"id": r.id, "day": r.day.isoformat(), "start_time": r.start_time, "hours": r.hours, "people": r.people,
            "note": r.note, "status": r.status, "visit_id": r.visit_id, "customer_name": name,
            "arrived_at": r.arrived_at.isoformat() if r.arrived_at else None}


async def day_counts(db, days: int = 14) -> list[dict]:
    """Public: how many tables are reserved per day (counts only, like «Voy a ir»)."""
    start = today()
    rows = dict((await db.execute(select(TableReservation.day, func.count()).where(
        TableReservation.day >= start, TableReservation.day < start + timedelta(days=days),
        TableReservation.status.in_(("booked", "arrived"))).group_by(TableReservation.day))).all())
    return [{"day": (start + timedelta(days=i)).isoformat(), "tables": rows.get(start + timedelta(days=i), 0)} for i in range(days)]


async def stats(db, days: int = 30) -> dict:
    """Staff metrics: show-up rate, time spent and games played by reserved groups."""
    from app.models.library import LibraryCopy, LibraryGame
    since = today() - timedelta(days=days)
    rs = (await db.execute(select(TableReservation).where(TableReservation.day >= since, TableReservation.day <= today()))).scalars().all()
    by = {s: sum(1 for r in rs if r.status == s) for s in ("arrived", "no_show", "cancelled", "booked")}
    visits = [r.visit_id for r in rs if r.visit_id]
    mins = []
    games: dict[str, list] = {}
    if visits:
        for v in (await db.execute(select(LibraryVisit).where(LibraryVisit.id.in_(visits)))).scalars():
            if v.closed_at:
                mins.append((v.closed_at - v.opened_at).total_seconds() / 60)
        for title, out, back in (await db.execute(select(LibraryGame.title, LibraryLoan.out_at, LibraryLoan.back_at)
                                                  .join(LibraryCopy, LibraryCopy.id == LibraryLoan.copy_id)
                                                  .join(LibraryGame, LibraryGame.id == LibraryCopy.game_id)
                                                  .where(LibraryLoan.visit_id.in_(visits)))).all():
            games.setdefault(title, []).append(((back or datetime.utcnow()) - out).total_seconds() / 60)
    decided = by["arrived"] + by["no_show"]
    return {"days": days, **by, "show_rate_pct": round(100 * by["arrived"] / decided) if decided else None,
            "avg_visit_minutes": round(sum(mins) / len(mins)) if mins else None,
            "games": sorted(({"title": t, "plays": len(v), "avg_minutes": round(sum(v) / len(v))} for t, v in games.items()),
                            key=lambda x: -x["plays"])[:10]}
