"""Sign-ups for list events (E9 task 6): sign up, waiting list, cancel (the first
person waiting gets the spot), attended, reminder the day before. Tournament
events use E3's tournament_player instead."""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import email
from app.config import settings
from app.models.customer import Customer
from app.models.event import Event, EventSignup, EventSpace
from app.store_time import day_bounds_utc, store_tz, today

LIVE = ("signed_up", "attended")   # take a seat


class SignupError(ValueError):
    pass


def event_url(e: Event) -> str:
    return f"{settings.public_base_url.rstrip('/')}/eventos/{e.id}"


def when_text(e: Event) -> str:
    from datetime import timezone
    s = e.starts_at.replace(tzinfo=timezone.utc).astimezone(store_tz())
    days = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
    months = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
    return f"{days[s.weekday()]} {s.day} de {months[s.month - 1]}, {s:%H:%M}"


async def counts(db: AsyncSession, event_id: int) -> dict:
    rows = dict((await db.execute(select(EventSignup.status, func.count()).where(EventSignup.event_id == event_id)
                                  .group_by(EventSignup.status))).all())
    return {"signed_up": sum(rows.get(s, 0) for s in LIVE), "waitlist": rows.get("waitlist", 0)}


def open_for_signup(e: Event, now: datetime | None = None, tournament_status: str | None = None) -> bool:
    """List events: until the start. Tournament events: while their tournament (if created) takes registrations."""
    if e.status != "scheduled" or e.visibility == "private" or e.starts_at <= (now or datetime.utcnow()):
        return False
    if e.signup_mode == "list":
        return True
    return e.signup_mode == "tournament" and bool(e.game_id) and tournament_status in (None, "registration")


async def _mail(db, s: EventSignup, e: Event, template: str, **extra) -> None:
    c = await db.get(Customer, s.customer_id) if s.customer_id else None
    if c is None or c.anonymized_at is not None or not c.is_active:
        return
    place = (await db.get(EventSpace, e.space_id)).name if e.space_id else ""
    await email.send(db, c.email, template, c.locale, name=c.name.split(" ")[0], url=event_url(e),
                     title=e.title, when=when_text(e), place=place, **extra)


async def _full(db, e: Event) -> bool:
    return e.capacity is not None and (await counts(db, e.id))["signed_up"] >= e.capacity


async def sign_up(db: AsyncSession, e: Event, *, customer: Customer | None = None, guest_name: str | None = None,
                  by_staff: bool = False) -> EventSignup:
    if not by_staff and not open_for_signup(e):
        raise SignupError("este evento no tiene inscripción en línea abierta")
    if by_staff and e.status == "cancelled":
        raise SignupError("el evento está cancelado")
    row = None
    if customer is not None:
        row = (await db.execute(select(EventSignup).where(EventSignup.event_id == e.id,
                                                          EventSignup.customer_id == customer.id))).scalar_one_or_none()
        if row is not None and row.status != "cancelled":
            return row   # already in
    status = "waitlist" if await _full(db, e) else "signed_up"
    if row is None:
        row = EventSignup(event_id=e.id, customer_id=customer.id if customer else None,
                          guest_name=(guest_name or "").strip() or None, status=status)
        db.add(row)
    else:
        row.status, row.reminded_at, row.created_at = status, None, datetime.utcnow()   # back of the waiting line
    await db.flush()
    if customer is not None:
        await _mail(db, row, e, "event_signup", waitlist=status == "waitlist")
    return row


async def promote(db: AsyncSession, e: Event) -> list[EventSignup]:
    """Fill free seats from the waiting list, first come first served, and email them."""
    moved = []
    if e.status != "scheduled" or e.starts_at <= datetime.utcnow():
        return moved
    while not await _full(db, e):
        nxt = (await db.execute(select(EventSignup).where(EventSignup.event_id == e.id, EventSignup.status == "waitlist")
                                .order_by(EventSignup.created_at, EventSignup.id).limit(1))).scalar_one_or_none()
        if nxt is None:
            break
        nxt.status = "signed_up"
        await db.flush()
        await _mail(db, nxt, e, "event_spot")
        moved.append(nxt)
    return moved


async def set_status(db: AsyncSession, s: EventSignup, status: str) -> EventSignup:
    e = await db.get(Event, s.event_id)
    s.status = status
    await db.flush()
    await promote(db, e)
    return s


async def notify_cancelled(db: AsyncSession, e: Event) -> int:
    rows = (await db.execute(select(EventSignup).where(EventSignup.event_id == e.id,
                                                       EventSignup.status.in_(("signed_up", "waitlist"))))).scalars().all()
    for s in rows:
        await _mail(db, s, e, "event_cancelled")
    return len(rows)


async def send_reminders(db: AsyncSession) -> int:
    """Email everyone signed up for an event that starts tomorrow (store day). Once per sign-up."""
    lo, hi = day_bounds_utc(today() + timedelta(days=1))
    rows = (await db.execute(select(EventSignup, Event).join(Event, Event.id == EventSignup.event_id).where(
        Event.starts_at >= lo, Event.starts_at < hi, Event.status == "scheduled",
        EventSignup.status == "signed_up", EventSignup.customer_id.is_not(None), EventSignup.reminded_at.is_(None)))).all()
    for s, e in rows:
        await _mail(db, s, e, "event_reminder")
        s.reminded_at = datetime.utcnow()
    return len(rows)


def signup_dict(s: EventSignup, c: Customer | None) -> dict:
    return {"id": s.id, "status": s.status, "customer_id": s.customer_id,
            "name": (c.name if c else s.guest_name) or "Invitado", "code": c.code if c else None,
            "email": c.email if c else None, "created_at": s.created_at.isoformat() if s.created_at else None}


async def mail_tournament(db: AsyncSession, c: Customer, e: Event, waitlist: bool = False) -> None:
    place = (await db.get(EventSpace, e.space_id)).name if e.space_id else ""
    await email.send(db, c.email, "event_signup", c.locale, name=c.name.split(" ")[0], url=event_url(e), title=e.title,
                     when=when_text(e), place=place, waitlist=waitlist)
