"""Private events (E9 task 9, R7): customer request → staff accept / propose / decline → private event.

Times are store-local (date + "HH:MM" + hours). Accepting creates a `private` event (visibility private,
kind private, no sign-ups) that blocks its space: it refuses to overlap another event in the same space
or in its parent / child space (the whole play area contains zones A and B)."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import email
from app.config import settings
from app.models.customer import Customer
from app.models.event import Event, EventSpace, PrivateEventRequest
from app.store_time import store_tz

OPEN = ("new", "proposed")
MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
DAYS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


class PrivateError(Exception):
    pass


def bounds(r: PrivateEventRequest) -> tuple[datetime, datetime]:
    h, m = (int(x) for x in r.start_time.split(":"))
    local = datetime.combine(r.date, time(h, m), tzinfo=store_tz())
    start = local.astimezone(timezone.utc).replace(tzinfo=None)
    return start, start + timedelta(hours=r.hours)


def when(r: PrivateEventRequest) -> str:
    return f"{DAYS[r.date.weekday()]} {r.date.day} de {MONTHS[r.date.month - 1]} a las {r.start_time} ({r.hours} h)"


def account_url() -> str:
    return f"{settings.public_base_url.rstrip('/')}/cuenta"


async def _space_ids(db, space_id: int | None) -> set[int]:
    if space_id is None:
        return set()
    sp = await db.get(EventSpace, space_id)
    ids = {space_id}
    if sp and sp.parent_id:
        ids.add(sp.parent_id)
    ids |= set((await db.execute(select(EventSpace.id).where(EventSpace.parent_id == space_id))).scalars())
    return ids


async def conflicts(db, r: PrivateEventRequest) -> list[Event]:
    start, end = bounds(r)
    ids = await _space_ids(db, r.space_id)
    q = select(Event).where(Event.status != "cancelled", Event.starts_at < end, Event.ends_at > start)
    q = q.where(Event.space_id.in_(ids)) if ids else q.where(or_(Event.space_id.is_(None), Event.space_id.is_not(None)))
    return list((await db.execute(q)).scalars())


def validate(d: date, start_time: str, hours: int, people: int) -> None:
    try:
        h, m = (int(x) for x in start_time.split(":"))
        assert 0 <= h < 24 and 0 <= m < 60
    except Exception as exc:
        raise PrivateError("hora inválida (usa HH:MM)") from exc
    if not 1 <= hours <= 12 or not 1 <= people <= 200:
        raise PrivateError("duración o personas fuera de rango")


async def mail(db, r: PrivateEventRequest, template: str) -> None:
    sp = await db.get(EventSpace, r.space_id) if r.space_id else None
    await email.send(db, r.contact_email, template, "es", name=r.contact_name.split(" ")[0], url=account_url(),
                     when=when(r), place=sp.name if sp else "", people=r.people, reply=r.staff_reply or "")


async def create(db: AsyncSession, c: Customer, data: dict) -> PrivateEventRequest:
    validate(data["date"], data["start_time"], data["hours"], data["people"])
    if data["date"] < datetime.now(store_tz()).date() + timedelta(days=1):
        raise PrivateError("pide tu evento con al menos un día de anticipación")
    if data.get("space_id"):
        sp = await db.get(EventSpace, data["space_id"])
        if sp is None or not sp.active or not sp.private_bookable:
            raise PrivateError("esa zona no se puede reservar")
        if data["people"] > sp.capacity:
            raise PrivateError(f"{sp.name} es para hasta {sp.capacity} personas")
    pending = (await db.execute(select(PrivateEventRequest.id).where(PrivateEventRequest.customer_id == c.id,
                                                                    PrivateEventRequest.status.in_(OPEN)))).scalars().all()
    if len(pending) >= 3:
        raise PrivateError("ya tienes 3 solicitudes pendientes; espera nuestra respuesta")
    r = PrivateEventRequest(customer_id=c.id, contact_name=c.name, contact_email=c.email, status="new", **data)
    db.add(r)
    await db.flush()
    await mail(db, r, "private_received")
    return r


async def accept(db: AsyncSession, r: PrivateEventRequest, reply: str | None, staff_id: int | None, force: bool = False) -> Event:
    if r.status not in OPEN:
        raise PrivateError("esta solicitud ya no está pendiente")
    clash = await conflicts(db, r)
    if clash and not force:
        raise PrivateError("choca con: " + ", ".join(e.title for e in clash[:3]))
    start, end = bounds(r)
    e = Event(kind="private", title=f"Privado: {r.occasion or r.contact_name}", starts_at=start, ends_at=end, status="scheduled",
              visibility="private", signup_mode="none", space_id=r.space_id, capacity=r.people, edited_by_hand=True,
              summary=f"{r.contact_name} · {r.contact_email}{' · ' + r.contact_phone if r.contact_phone else ''}",
              description_md=r.notes, created_by=staff_id)
    db.add(e)
    await db.flush()
    r.status, r.event_id, r.staff_reply = "accepted", e.id, reply or r.staff_reply
    await mail(db, r, "private_accepted")
    return e


async def propose(db: AsyncSession, r: PrivateEventRequest, d: date, start_time: str, hours: int, space_id: int | None, reply: str | None) -> None:
    if r.status not in OPEN:
        raise PrivateError("esta solicitud ya no está pendiente")
    validate(d, start_time, hours, r.people)
    r.date, r.start_time, r.hours, r.space_id, r.status, r.staff_reply = d, start_time, hours, space_id, "proposed", reply
    if await conflicts(db, r):
        raise PrivateError("la fecha propuesta también está ocupada")
    await mail(db, r, "private_proposed")


async def decline(db: AsyncSession, r: PrivateEventRequest, reply: str | None) -> None:
    if r.status not in OPEN:
        raise PrivateError("esta solicitud ya no está pendiente")
    r.status, r.staff_reply = "declined", reply
    await mail(db, r, "private_declined")


async def cancel_by_customer(db: AsyncSession, r: PrivateEventRequest) -> None:
    if r.status not in (*OPEN, "accepted"):
        raise PrivateError("esta solicitud ya está cerrada")
    if r.event_id:
        e = await db.get(Event, r.event_id)
        if e is not None and e.starts_at <= datetime.utcnow():
            raise PrivateError("el evento ya empezó")
        if e is not None:
            e.status = "cancelled"
    r.status = "cancelled"


async def to_dict(db, r: PrivateEventRequest, staff: bool = False) -> dict:
    sp = await db.get(EventSpace, r.space_id) if r.space_id else None
    d = {"id": r.id, "date": r.date.isoformat(), "start_time": r.start_time, "hours": r.hours, "people": r.people,
         "space_id": r.space_id, "space": sp.name if sp else None, "occasion": r.occasion, "notes": r.notes, "status": r.status,
         "staff_reply": r.staff_reply, "event_id": r.event_id, "when": when(r),
         "created_at": r.created_at.isoformat() if r.created_at else None}
    if staff:
        d.update(contact_name=r.contact_name, contact_email=r.contact_email, contact_phone=r.contact_phone, customer_id=r.customer_id,
                 conflicts=[{"id": e.id, "title": e.title} for e in await conflicts(db, r)] if r.status in OPEN else [])
    return d
