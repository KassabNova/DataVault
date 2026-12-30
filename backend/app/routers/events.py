"""Events calendar API (E9 task 3). Public: upcoming public events, detail
(public or unlisted), iCal. Staff: CRUD for events, series and spaces."""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.event import Event, EventSeries, EventSignup, EventSpace
from app.models.tournament import Tournament, TournamentPlayer
from app.models.customer import Customer
from app.security.deps import Actor, actor, get_current_customer, require_customer
from app.services import signups as su
from app.services import events as svc
from app.services.audit import log_action
from app.store_time import day_bounds_utc, today

public_router = APIRouter(prefix="/api/v1/public/events", tags=["events"])
router = APIRouter(prefix="/api/v1", tags=["events"])
KINDS = "^(tournament|casual|release|league|ludoteca|private|other)$"


async def _spaces(db) -> dict[int, str]:
    return dict((await db.execute(select(EventSpace.id, EventSpace.name))).all())


async def _signed(db, ids: list[int]) -> dict[int, int]:
    if not ids:
        return {}
    a = dict((await db.execute(select(EventSignup.event_id, func.count()).where(
        EventSignup.event_id.in_(ids), EventSignup.status.in_(("signed_up", "attended"))).group_by(EventSignup.event_id))).all())
    b = dict((await db.execute(select(Tournament.event_id, func.count()).join(TournamentPlayer, TournamentPlayer.tournament_id == Tournament.id)
                               .where(Tournament.event_id.in_(ids), TournamentPlayer.status.not_in(("cancelled", "waitlist")))
                               .group_by(Tournament.event_id))).all())
    return {i: a.get(i, 0) + b.get(i, 0) for i in ids}


async def _list(db, start: date, end: date, game: str | None, kind: str | None, public: bool) -> list[dict]:
    lo, _ = day_bounds_utc(start)
    _, hi = day_bounds_utc(end)
    q = select(Event).where(Event.starts_at >= lo, Event.starts_at < hi)
    if public:
        q = q.where(Event.visibility == "public", Event.status != "cancelled")
    if game:
        q = q.where(Event.game_id == game)
    if kind:
        q = q.where(Event.kind == kind)
    rows = (await db.execute(q.order_by(Event.starts_at))).scalars().all()
    spaces, signed = await _spaces(db), await _signed(db, [e.id for e in rows])
    tstat = dict((await db.execute(select(Tournament.event_id, Tournament.status).where(
        Tournament.event_id.in_([e.id for e in rows])))).all()) if rows else {}
    return [{**svc.event_dict(e, spaces.get(e.space_id), signed.get(e.id)),
             "signup_open": su.open_for_signup(e, tournament_status=tstat.get(e.id))} for e in rows]


@public_router.get("")
async def public_list(start: date | None = None, end: date | None = None, game: str | None = None, kind: str | None = None,
                      db: AsyncSession = Depends(get_db)):
    start = start or today()
    end = end or start + timedelta(days=42)
    if (end - start).days > 120:
        raise HTTPException(422, "máximo 120 días")
    return await _list(db, start, end, game, kind, public=True)


def _ics_text(rows: list[Event]) -> str:
    stamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    esc = lambda s: (s or "").replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")  # noqa: E731
    base = settings.public_base_url.rstrip("/")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Sector Seven//Eventos//ES", "X-WR-CALNAME:Sector Seven"]
    for e in rows:
        lines += ["BEGIN:VEVENT", f"UID:event-{e.id}@sectorseven.mx", f"DTSTAMP:{stamp}",
                  f"DTSTART:{e.starts_at:%Y%m%dT%H%M%S}Z", f"DTEND:{e.ends_at:%Y%m%dT%H%M%S}Z",
                  f"SUMMARY:{esc(e.title)}", f"DESCRIPTION:{esc(e.summary)}", f"URL:{base}/eventos/{e.id}",
                  "STATUS:CANCELLED" if e.status == "cancelled" else "STATUS:CONFIRMED", "END:VEVENT"]
    return "\r\n".join(lines + ["END:VCALENDAR"]) + "\r\n"


@public_router.get("/calendar.ics")
async def ics(db: AsyncSession = Depends(get_db)):
    lo, _ = day_bounds_utc(today() - timedelta(days=7))
    rows = (await db.execute(select(Event).where(Event.visibility == "public", Event.starts_at >= lo)
                             .order_by(Event.starts_at).limit(500))).scalars().all()
    return Response(_ics_text(rows), media_type="text/calendar; charset=utf-8")


@public_router.get("/spaces")
async def public_spaces(db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(EventSpace).where(EventSpace.active.is_(True), EventSpace.private_bookable.is_(True))
                             .order_by(EventSpace.sort))).scalars().all()
    return [{"id": x.id, "name": x.name, "capacity": x.capacity, "description": x.description} for x in rows]


@public_router.get("/mine")
async def my_events(db: AsyncSession = Depends(get_db), customer: Customer = Depends(require_customer)):
    """The logged-in customer's sign-ups: upcoming first, then the last 10 past ones."""
    rows = (await db.execute(select(EventSignup, Event).join(Event, Event.id == EventSignup.event_id)
                             .where(EventSignup.customer_id == customer.id, EventSignup.status != "cancelled")
                             .order_by(Event.starts_at))).all()
    spaces, now = await _spaces(db), datetime.utcnow()
    def item(s, e):
        return {**svc.event_dict(e, spaces.get(e.space_id)), "signup_status": s.status, "signup_id": s.id}
    upcoming = [item(s, e) for s, e in rows if e.ends_at >= now]
    past = [item(s, e) for s, e in reversed(rows) if e.ends_at < now][:10]
    return {"upcoming": upcoming, "past": past}


async def _public_event(db, eid: int) -> Event:
    e = await db.get(Event, eid)
    if e is None or e.visibility == "private":
        raise HTTPException(404, "evento no encontrado")
    return e


@public_router.get("/{eid}")
async def public_detail(eid: int, db: AsyncSession = Depends(get_db),
                        customer: Customer | None = Depends(get_current_customer)):
    e = await _public_event(db, eid)
    c = await su.counts(db, e.id)
    out = svc.event_dict(e, (await _spaces(db)).get(e.space_id), (await _signed(db, [e.id])).get(e.id))
    t = (await db.execute(select(Tournament).where(Tournament.event_id == e.id))).scalar_one_or_none()
    out["tournament"] = {"id": t.id, "status": t.status, "public_code": t.public_code} if t else None
    out["waitlist"] = c["waitlist"]
    out["signup_open"] = su.open_for_signup(e, tournament_status=t.status if t else None)
    mine = None
    if customer is not None:
        if e.signup_mode == "tournament" and t is not None:
            st = (await db.execute(select(TournamentPlayer.status).where(TournamentPlayer.tournament_id == t.id,
                                                                         TournamentPlayer.customer_id == customer.id))).scalar_one_or_none()
            mine = {"registered": "signed_up", "checked_in": "signed_up", "waitlist": "waitlist", "dropped": "attended"}.get(st or "")
        else:
            mine = (await db.execute(select(EventSignup.status).where(EventSignup.event_id == e.id,
                                                                      EventSignup.customer_id == customer.id))).scalar_one_or_none()
    out["my_signup"] = mine if mine != "cancelled" else None
    if t is not None:
        waiting = (await db.execute(select(func.count()).select_from(TournamentPlayer).where(
            TournamentPlayer.tournament_id == t.id, TournamentPlayer.status == "waitlist"))).scalar()
        out["waitlist"] = waiting
    return out


async def _tournament_signup(db, e: Event, customer: Customer, cancel: bool = False) -> dict:
    from app.routers import tournaments as tr
    t = (await db.execute(select(Tournament).where(Tournament.event_id == e.id))).scalar_one_or_none()
    if not su.open_for_signup(e, tournament_status=t.status if t else None):
        raise HTTPException(409, "la inscripción en línea a este torneo está cerrada")
    t = t or await tr.ensure_tournament(db, e)
    if cancel:
        p = (await db.execute(select(TournamentPlayer).where(TournamentPlayer.tournament_id == t.id,
                                                             TournamentPlayer.customer_id == customer.id))).scalar_one_or_none()
        if p is None or p.status in ("cancelled", "dropped"):
            raise HTTPException(404, "no estás inscrito a este evento")
        p.status = "cancelled"
        await db.flush()
        await tr.promote_waitlist(db, t)
        status = "cancelled"
    else:
        p = await tr.add_player(db, t, customer.name, customer.id, check_in=False)
        status = "waitlist" if p.status == "waitlist" else "signed_up"
        await su.mail_tournament(db, customer, e, waitlist=p.status == "waitlist")
    await db.commit()
    seated = (await db.execute(select(func.count()).select_from(TournamentPlayer).where(
        TournamentPlayer.tournament_id == t.id, TournamentPlayer.status.in_(("registered", "checked_in"))))).scalar()
    return {"status": status, "signed_up": seated}


@public_router.post("/{eid}/signup")
async def public_signup(eid: int, db: AsyncSession = Depends(get_db), customer: Customer = Depends(require_customer)):
    e = await _public_event(db, eid)
    if e.signup_mode == "tournament":
        return await _tournament_signup(db, e, customer)
    try:
        s = await su.sign_up(db, e, customer=customer)
    except su.SignupError as exc:
        raise HTTPException(409, str(exc))
    await db.commit()
    return {"status": s.status, **await su.counts(db, e.id)}


@public_router.delete("/{eid}/signup")
async def public_cancel_signup(eid: int, db: AsyncSession = Depends(get_db), customer: Customer = Depends(require_customer)):
    e = await _public_event(db, eid)
    if e.signup_mode == "tournament":
        return await _tournament_signup(db, e, customer, cancel=True)
    s = (await db.execute(select(EventSignup).where(EventSignup.event_id == e.id,
                                                    EventSignup.customer_id == customer.id))).scalar_one_or_none()
    if s is None or s.status in ("cancelled", "attended"):
        raise HTTPException(404, "no estás inscrito a este evento")
    if e.starts_at <= datetime.utcnow():
        raise HTTPException(409, "el evento ya empezó; avisa en tienda")
    await su.set_status(db, s, "cancelled")
    await db.commit()
    return {"status": "cancelled", **await su.counts(db, e.id)}


# ---- staff -------------------------------------------------------------------

class EventIn(BaseModel):
    title: str | None = Field(None, min_length=1)
    kind: str | None = Field(None, pattern=KINDS)
    game_id: str | None = None
    format: str | None = None
    starts_at: datetime | None = None   # UTC
    ends_at: datetime | None = None
    capacity: int | None = Field(None, ge=1)
    entry_fee_cents: int | None = Field(None, ge=0)
    space_id: int | None = None
    summary: str | None = None
    description_md: str | None = None
    prizes_text: str | None = None
    signup_mode: str | None = Field(None, pattern="^(none|list|tournament)$")
    visibility: str | None = Field(None, pattern="^(public|unlisted|private)$")
    status: str | None = Field(None, pattern="^(scheduled|cancelled|completed)$")
    pokemon_id: str | None = Field(None, pattern=r"^\d{2}-\d{2}-\d{6}$")   # E9 task 8: sanctioned Play! Pokémon tournament id


class PokemonPasteIn(BaseModel):
    text: str = Field("", max_length=20000)
    url: str = Field("", max_length=1000)


@router.post("/events/pokemon/parse")
async def pokemon_parse(body: PokemonPasteIn, db: AsyncSession = Depends(get_db)):
    """Pre-fill a Play! Pokémon event from text copied off its event page (the locator can't be read automatically)."""
    from app.events_import import pokemon
    out = pokemon.parse(body.text, body.url)
    if out.get("pokemon_id"):
        dup = (await db.execute(select(Event.id).where(Event.source == "pokemon", Event.external_id == out["pokemon_id"]))).scalar()
        out["existing_event_id"] = dup
    return out


@router.get("/events")
async def staff_list(start: date | None = None, end: date | None = None, db: AsyncSession = Depends(get_db)):
    """Every event in the window (all visibilities, cancelled included) with conflict flags."""
    start = start or today() - timedelta(days=7)
    end = end or start + timedelta(days=60)
    if (end - start).days > 120:
        raise HTTPException(422, "el rango máximo es de 120 días")
    lo, _ = day_bounds_utc(start)
    _, hi = day_bounds_utc(end)
    rows = (await db.execute(select(Event).where(Event.starts_at < hi, Event.ends_at > lo).order_by(Event.starts_at))).scalars().all()
    spaces = (await db.execute(select(EventSpace.id, EventSpace.name, EventSpace.parent_id))).all()
    names, parents = {i: n for i, n, _ in spaces}, {i: p for i, _, p in spaces}
    signed = await _signed(db, [e.id for e in rows])
    tours = dict((await db.execute(select(Tournament.event_id, Tournament.id).where(
        Tournament.event_id.in_([e.id for e in rows])))).all()) if rows else {}
    from app.settings_registry import get_setting
    hours = svc.parse_open_hours(await get_setting(db, "events_open_hours"))
    flags = svc.conflicts(list(rows), parents, hours)
    out = []
    for e in rows:
        d = svc.event_dict(e, names.get(e.space_id), signed.get(e.id))
        d.update(conflicts=flags.get(e.id, []), edited_by_hand=e.edited_by_hand, tournament_id=tours.get(e.id))
        out.append(d)
    return out


@router.get("/events/calendar-meta")
async def calendar_meta(db: AsyncSession = Depends(get_db)):
    """What the staff calendar needs besides events: opening hours (parsed) and spaces."""
    from app.settings_registry import get_setting
    raw = await get_setting(db, "events_open_hours")
    return {"open_hours": svc.parse_open_hours(raw), "open_hours_raw": raw or "",
            "spaces": await list_spaces(db)}


@router.post("/events", status_code=201)
async def create_event(body: EventIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    if not body.title or not body.starts_at:
        raise HTTPException(422, "falta el título o la fecha")
    data = body.model_dump(exclude_none=True)
    pid = data.pop("pokemon_id", None)
    if pid:
        if (await db.execute(select(Event.id).where(Event.source == "pokemon", Event.external_id == pid))).first():
            raise HTTPException(409, f"el torneo {pid} ya está en el calendario")
        data.update(source="pokemon", external_id=pid, game_id=data.get("game_id") or "pokemon")
    data["starts_at"] = body.starts_at.replace(tzinfo=None)
    data["ends_at"] = (body.ends_at or body.starts_at + timedelta(hours=4)).replace(tzinfo=None)
    if data["ends_at"] <= data["starts_at"]:
        raise HTTPException(422, "el evento termina antes de empezar")
    e = Event(**data, edited_by_hand=True, created_by=who.staff.id if who.staff else None)
    db.add(e)
    await db.flush()
    await log_action(db, "event", e.id, "create", {"title": e.title}, actor=who)
    await db.commit()
    return svc.event_dict(e)


@router.post("/events/{eid}/unlink")
async def unlink_event(eid: int, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    """«Desvincular»: the event becomes fully local; the import won't touch or recreate it."""
    e = await db.get(Event, eid)
    if e is None:
        raise HTTPException(404, "evento no encontrado")
    if e.source == "local":
        raise HTTPException(409, "el evento ya es local")
    old = (e.source, e.external_id)
    e.source, e.external_id, e.external_locked_fields = "local", None, None
    await log_action(db, "event", e.id, "unlink", {"source": old[0], "external_id": old[1]}, actor=who)
    await db.commit()
    return svc.event_dict(e)


@router.patch("/events/{eid}")
async def edit_event(eid: int, body: EventIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    e = await db.get(Event, eid)
    if e is None:
        raise HTTPException(404, "evento no encontrado")
    data = body.model_dump(exclude_unset=True)
    data.pop("pokemon_id", None)
    for k in ("starts_at", "ends_at"):
        if data.get(k):
            data[k] = data[k].replace(tzinfo=None)
    if e.source != "local" and e.external_locked_fields:   # R5.4: what Wizards says stays as Wizards says
        import json as _json
        locked = [k for k in _json.loads(e.external_locked_fields) if k in data and data[k] != getattr(e, k)]
        if locked:
            raise HTTPException(409, f"campos importados de {e.source}: {', '.join(locked)}. Desvincula el evento para cambiarlos")
    for k, v in data.items():
        setattr(e, k, v)
    if e.ends_at <= e.starts_at:
        raise HTTPException(422, "el evento termina antes de empezar")
    e.edited_by_hand = True  # series regeneration leaves it alone
    if data.get("status") == "cancelled":
        await su.notify_cancelled(db, e)
    elif "capacity" in data or data.get("status") == "scheduled":
        await su.promote(db, e)
    await log_action(db, "event", e.id, "cancel" if data.get("status") == "cancelled" else "update",
                     {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in data.items()}, actor=who)
    await db.commit()
    return svc.event_dict(e)


class FollowingIn(EventIn):
    """`EventIn` fields applied to this instance and every later one of its series."""


@router.post("/events/{eid}/following")
async def edit_this_and_following(eid: int, body: FollowingIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    """'Este y los siguientes': the series is split at this event. The old series ends the day before;
    a new series carries the changes from this date on, and later instances move to it."""
    e = await db.get(Event, eid)
    if e is None:
        raise HTTPException(404, "evento no encontrado")
    old = await db.get(EventSeries, e.series_id) if e.series_id else None
    if old is None:
        raise HTTPException(409, "este evento no es parte de una serie")
    data = body.model_dump(exclude_unset=True)
    data.pop("status", None)
    new_start = (data.pop("starts_at", None) or e.starts_at).replace(tzinfo=None)
    new_end = (data.pop("ends_at", None) or new_start + (e.ends_at - e.starts_at)).replace(tzinfo=None)
    if new_end <= new_start:
        raise HTTPException(422, "el evento termina antes de empezar")
    delta = new_start - e.starts_at
    local = svc._local(new_start)
    this_day = svc._local(e.starts_at).date()

    new = EventSeries(**{f: getattr(old, f) for f in svc.TEMPLATE}, rule=old.rule, interval=old.interval, nth=old.nth,
                      generate_weeks=old.generate_weeks, ends_on=old.ends_on, active=True,
                      weekday=local.weekday(), start_time=f"{local.hour:02d}:{local.minute:02d}",
                      duration_minutes=int((new_end - new_start).total_seconds() // 60), starts_on=local.date())
    for k, v in data.items():
        if k in svc.TEMPLATE:
            setattr(new, k, v)
    db.add(new)
    old.ends_on = this_day - timedelta(days=1)
    await db.flush()
    following = (await db.execute(select(Event).where(Event.series_id == old.id, Event.starts_at >= e.starts_at,
                                                      Event.status != "cancelled"))).scalars().all()
    for ev in following:   # keep the rows (and their sign-ups); generate() refreshes them from the new series
        ev.series_id, ev.edited_by_hand = new.id, False
        ev.starts_at, ev.ends_at = ev.starts_at + delta, ev.starts_at + delta + (new_end - new_start)
    await db.flush()
    await svc.generate(db, old)
    n = await svc.generate(db, new)
    await log_action(db, "event_series", new.id, "split", {"from_series": old.id, "from_event": e.id, **{
        k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in data.items()}}, actor=who)
    await db.commit()
    return {"series_id": new.id, "moved_events": len(following), "created_events": n}


class SeriesIn(BaseModel):
    title: str = Field(..., min_length=1)
    weekday: int = Field(..., ge=0, le=6)
    start_time: str = Field(..., pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    rule: str = Field("weekly", pattern="^(weekly|every_n_weeks|monthly_nth_weekday)$")
    interval: int = Field(1, ge=1, le=8)
    nth: int | None = Field(None, ge=1, le=5)
    duration_minutes: int = Field(240, ge=15, le=1440)
    kind: str = Field("tournament", pattern=KINDS)
    game_id: str | None = None
    format: str | None = None
    capacity: int | None = Field(None, ge=1)
    entry_fee_cents: int = Field(0, ge=0)
    space_id: int | None = None
    summary: str | None = None
    signup_mode: str = Field("tournament", pattern="^(none|list|tournament)$")
    active: bool = True


@router.get("/event-series")
async def list_series(db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(EventSeries).order_by(EventSeries.weekday, EventSeries.start_time))).scalars().all()
    return [{"id": s.id, "active": s.active, "weekday": s.weekday, "start_time": s.start_time, "rule": s.rule,
             "interval": s.interval, "nth": s.nth, "duration_minutes": s.duration_minutes,
             **{f: getattr(s, f) for f in svc.TEMPLATE}} for s in rows]


@router.post("/event-series", status_code=201)
async def create_series(body: SeriesIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    s = EventSeries(**body.model_dump())
    db.add(s)
    await db.flush()
    n = await svc.generate(db, s)
    await log_action(db, "event_series", s.id, "create", {"title": s.title}, actor=who)
    await db.commit()
    return {"id": s.id, "created_events": n}


@router.patch("/event-series/{sid}")
async def edit_series(sid: int, body: SeriesIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    s = await db.get(EventSeries, sid)
    if s is None:
        raise HTTPException(404, "serie no encontrada")
    for k, v in body.model_dump().items():
        setattr(s, k, v)
    if not s.active:  # turning a series off cancels its future untouched events
        for e in (await db.execute(select(Event).where(Event.series_id == sid, Event.starts_at >= datetime.utcnow(),
                                                       Event.edited_by_hand.is_(False)))).scalars():
            e.status = "cancelled"
    n = await svc.generate(db, s)
    await log_action(db, "event_series", s.id, "update", body.model_dump(), actor=who)
    await db.commit()
    return {"id": s.id, "created_events": n}


@router.get("/event-spaces")
async def list_spaces(db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(EventSpace).order_by(EventSpace.sort))).scalars().all()
    return [{"id": s.id, "name": s.name, "capacity": s.capacity, "parent_id": s.parent_id, "private_bookable": s.private_bookable,
             "description": s.description, "active": s.active} for s in rows]


# ---- staff: sign-up lists ------------------------------------------------------------------

@router.get("/events/{eid}/signups")
async def staff_signups(eid: int, db: AsyncSession = Depends(get_db)):
    e = await db.get(Event, eid)
    if e is None:
        raise HTTPException(404, "evento no encontrado")
    rows = (await db.execute(select(EventSignup, Customer).outerjoin(Customer, Customer.id == EventSignup.customer_id)
                             .where(EventSignup.event_id == eid).order_by(EventSignup.created_at, EventSignup.id))).all()
    order = {"attended": 0, "signed_up": 1, "waitlist": 2, "cancelled": 3}
    out = sorted((su.signup_dict(s, c) for s, c in rows), key=lambda r: order.get(r["status"], 9))
    return {"rows": out, **await su.counts(db, eid), "capacity": e.capacity}


class StaffSignupIn(BaseModel):
    customer_id: int | None = None
    guest_name: str | None = Field(None, max_length=120)


@router.post("/events/{eid}/signups", status_code=201)
async def staff_add_signup(eid: int, body: StaffSignupIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    e = await db.get(Event, eid)
    if e is None:
        raise HTTPException(404, "evento no encontrado")
    c = await db.get(Customer, body.customer_id) if body.customer_id else None
    if body.customer_id and (c is None or c.anonymized_at is not None):
        raise HTTPException(404, "cliente no encontrado")
    if c is None and not (body.guest_name or "").strip():
        raise HTTPException(422, "elige un cliente o escribe un nombre")
    try:
        s = await su.sign_up(db, e, customer=c, guest_name=body.guest_name, by_staff=True)
    except su.SignupError as exc:
        raise HTTPException(409, str(exc))
    await log_action(db, "event_signup", s.id, "create", {"event_id": eid, "status": s.status}, actor=who)
    await db.commit()
    return su.signup_dict(s, c)


class SignupStatusIn(BaseModel):
    status: str = Field(..., pattern="^(signed_up|waitlist|cancelled|attended)$")


@router.patch("/event-signups/{sid}")
async def staff_set_signup(sid: int, body: SignupStatusIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    s = await db.get(EventSignup, sid)
    if s is None:
        raise HTTPException(404, "inscripción no encontrada")
    old = s.status
    await su.set_status(db, s, body.status)
    await log_action(db, "event_signup", s.id, "status", {"from": old, "to": body.status}, actor=who)
    await db.commit()
    return su.signup_dict(s, await db.get(Customer, s.customer_id) if s.customer_id else None)


# ---- private events (E9 task 9, R7) ---------------------------------------------------------------

from datetime import date as _date  # noqa: E402

from app.models.event import PrivateEventRequest  # noqa: E402
from app.services import private_events as pe  # noqa: E402


class PrivateRequestIn(BaseModel):
    date: _date
    start_time: str = Field(..., max_length=5)
    hours: int = Field(..., ge=1, le=12)
    people: int = Field(..., ge=1, le=200)
    space_id: int | None = None
    occasion: str | None = Field(None, max_length=80)
    contact_phone: str | None = Field(None, max_length=30)
    notes: str | None = Field(None, max_length=1000)


@public_router.get("/private/info")
async def private_info(db: AsyncSession = Depends(get_db)):
    """«Celebra en Sector Seven»: bookable spaces and the store's texts (R7.1)."""
    from app.settings_registry import get_setting
    rows = (await db.execute(select(EventSpace).where(EventSpace.active.is_(True), EventSpace.private_bookable.is_(True))
                             .order_by(EventSpace.sort, EventSpace.id))).scalars().all()
    lines = lambda v: [x.strip() for x in (v or "").splitlines() if x.strip()]  # noqa: E731
    return {"spaces": [{"id": x.id, "name": x.name, "capacity": x.capacity, "description": x.description, "photo_url": x.photo_url} for x in rows],
            "included": lines(await get_setting(db, "private_events_included")),
            "prices": await get_setting(db, "private_events_prices"),
            "rules": lines(await get_setting(db, "private_events_rules"))}


@public_router.post("/private", status_code=201)
async def request_private(body: PrivateRequestIn, db: AsyncSession = Depends(get_db), customer: Customer = Depends(require_customer)):
    try:
        r = await pe.create(db, customer, body.model_dump())
    except pe.PrivateError as exc:
        raise HTTPException(422, str(exc))
    await db.commit()
    return await pe.to_dict(db, r)


@public_router.get("/private/mine")
async def my_private(db: AsyncSession = Depends(get_db), customer: Customer = Depends(require_customer)):
    rows = (await db.execute(select(PrivateEventRequest).where(PrivateEventRequest.customer_id == customer.id)
                             .order_by(PrivateEventRequest.date.desc()).limit(20))).scalars().all()
    return [await pe.to_dict(db, r) for r in rows]


async def _mine(db, rid: int, customer: Customer) -> PrivateEventRequest:
    r = await db.get(PrivateEventRequest, rid)
    if r is None or r.customer_id != customer.id:
        raise HTTPException(404, "solicitud no encontrada")
    return r


@public_router.post("/private/{rid}/accept-proposal")
async def accept_proposal(rid: int, db: AsyncSession = Depends(get_db), customer: Customer = Depends(require_customer)):
    """The customer takes the date staff proposed: the event is confirmed (staff already checked the space)."""
    r = await _mine(db, rid, customer)
    if r.status != "proposed":
        raise HTTPException(409, "no hay una propuesta que aceptar")
    try:
        await pe.accept(db, r, None, None)
    except pe.PrivateError as exc:
        raise HTTPException(409, f"{exc}; escríbenos para ver otra fecha")
    await db.commit()
    return await pe.to_dict(db, r)


@public_router.post("/private/{rid}/cancel")
async def cancel_private(rid: int, db: AsyncSession = Depends(get_db), customer: Customer = Depends(require_customer)):
    r = await _mine(db, rid, customer)
    try:
        await pe.cancel_by_customer(db, r)
    except pe.PrivateError as exc:
        raise HTTPException(409, str(exc))
    await db.commit()
    return await pe.to_dict(db, r)


@router.get("/private-event-requests")
async def staff_private_list(status: str | None = None, db: AsyncSession = Depends(get_db)):
    q = select(PrivateEventRequest).order_by(PrivateEventRequest.date)
    q = q.where(PrivateEventRequest.status == status) if status else q.where(PrivateEventRequest.status.in_(pe.OPEN))
    return [await pe.to_dict(db, r, staff=True) for r in (await db.execute(q.limit(200))).scalars()]


class PrivateActionIn(BaseModel):
    action: str                       # accept | propose | decline
    reply: str | None = Field(None, max_length=1000)
    force: bool = False               # accept despite a clash (staff knows better)
    date: _date | None = None         # propose
    start_time: str | None = None
    hours: int | None = None
    space_id: int | None = None


@router.post("/private-event-requests/{rid}")
async def staff_private_action(rid: int, body: PrivateActionIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    r = await db.get(PrivateEventRequest, rid)
    if r is None:
        raise HTTPException(404, "solicitud no encontrada")
    staff_id = who.staff.id if who.staff else None
    try:
        if body.action == "accept":
            await pe.accept(db, r, body.reply, staff_id, force=body.force)
        elif body.action == "propose":
            if not (body.date and body.start_time):
                raise pe.PrivateError("indica la fecha y hora propuestas")
            await pe.propose(db, r, body.date, body.start_time, body.hours or r.hours, body.space_id if body.space_id is not None else r.space_id, body.reply)
        elif body.action == "decline":
            await pe.decline(db, r, body.reply)
        else:
            raise pe.PrivateError("acción inválida")
    except pe.PrivateError as exc:
        await db.rollback()
        raise HTTPException(409, str(exc))
    await log_action(db, "private_event_request", r.id, body.action, {"reply": body.reply, "event_id": r.event_id}, actor=who)
    await db.commit()
    return await pe.to_dict(db, r, staff=True)
