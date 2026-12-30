"""Events calendar (E9). Series instances are created ahead of time so the
calendar is a plain list of events. Times stored as naive UTC; a series'
`start_time` is store-local wall time, so DST changes keep "19:00" at 19:00."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.event import Event, EventSeries
from app.store_time import store_tz, today

TEMPLATE = ("kind", "game_id", "title", "format", "capacity", "entry_fee_cents", "space_id", "summary",
            "description_md", "prizes_text", "cover_url", "signup_mode", "visibility")


def to_utc(day: date, hhmm: str) -> datetime:
    h, m = (int(x) for x in hhmm.split(":"))
    return datetime.combine(day, time(h, m), store_tz()).astimezone(timezone.utc).replace(tzinfo=None)


def instances(s: EventSeries, start: date, weeks: int) -> list[date]:
    """Pure: store-local dates of a series from `start` for `weeks` weeks."""
    first = max(start, s.starts_on or start)
    end = first + timedelta(weeks=weeks)
    if s.ends_on:
        end = min(end, s.ends_on + timedelta(days=1))
    out = []
    d = first + timedelta(days=(s.weekday - first.weekday()) % 7)
    anchor = s.starts_on or date(2026, 1, 5)  # a Monday; keeps every-n-weeks stable
    while d < end:
        if s.rule == "weekly" or (s.rule == "every_n_weeks" and ((d - anchor).days // 7) % max(s.interval, 1) == 0):
            out.append(d)
        elif s.rule == "monthly_nth_weekday" and s.nth and (d.day - 1) // 7 + 1 == s.nth:
            out.append(d)
        d += timedelta(days=7)
    return out


async def _drop_orphan(db: AsyncSession, ev: Event) -> None:
    """A future untouched instance the series no longer produces: delete it, or cancel it if people are on it."""
    from app.models.event import EventSignup
    from app.models.tournament import Tournament
    used = (await db.execute(select(EventSignup.id).where(EventSignup.event_id == ev.id).limit(1))).first() or \
        (await db.execute(select(Tournament.id).where(Tournament.event_id == ev.id).limit(1))).first()
    if used:
        ev.status = "cancelled"
    else:
        await db.delete(ev)


async def generate(db: AsyncSession, s: EventSeries, now: datetime | None = None) -> int:
    """Create missing future instances; refresh future untouched ones; remove untouched
    future ones the series no longer produces (after a time, day or end-date change)."""
    if not s.active:
        return 0
    now = now or datetime.utcnow()
    existing = {e.starts_at: e for e in (await db.execute(select(Event).where(Event.series_id == s.id,
                                                                              Event.starts_at >= now))).scalars()}
    wanted = [to_utc(d, s.start_time) for d in instances(s, today(), s.generate_weeks)]
    horizon = max(wanted, default=now)
    for start, ev in existing.items():
        if start not in wanted and not ev.edited_by_hand and ev.status == "scheduled" and start <= horizon:
            await _drop_orphan(db, ev)
    if s.ends_on:   # instances past a new end date go too
        for start, ev in existing.items():
            if start > horizon and not ev.edited_by_hand and ev.status == "scheduled" and start not in wanted:
                await _drop_orphan(db, ev)
    created = 0
    for start in wanted:
        if start < now:
            continue
        ev = existing.get(start)
        if ev is None:
            ev = Event(series_id=s.id, starts_at=start, ends_at=start + timedelta(minutes=s.duration_minutes), status="scheduled")
            db.add(ev)
            created += 1
        elif ev.edited_by_hand:
            continue
        for f in TEMPLATE:
            setattr(ev, f, getattr(s, f))
        ev.ends_at = start + timedelta(minutes=s.duration_minutes)
    await db.flush()
    return created


def event_dict(e: Event, space_name: str | None = None, signed: int | None = None) -> dict:
    out = {f: getattr(e, f) for f in TEMPLATE}
    out.update(id=e.id, series_id=e.series_id, status=e.status, source=e.source, space_name=space_name,
               external_id=getattr(e, "external_id", None),
               locked_fields=__import__("json").loads(e.external_locked_fields) if getattr(e, "external_locked_fields", None) else [],
               starts_at=e.starts_at.isoformat(), ends_at=e.ends_at.isoformat(), signed_up=signed)
    return out


# ---- staff calendar: conflicts ---------------------------------------------------------------

def parse_open_hours(raw: str | None) -> list[tuple[int, int] | None] | None:
    """'12:00-22:00,...' (7 items, Mon..Sun; 'cerrado' = closed) -> minutes per weekday. None when unset or invalid."""
    parts = [p.strip().lower() for p in (raw or "").split(",") if p.strip()]
    if len(parts) != 7:
        return None
    out: list[tuple[int, int] | None] = []
    for p in parts:
        if p in ("cerrado", "closed", "-"):
            out.append(None)
            continue
        try:
            a, b = p.split("-")
            ha, ma = (int(x) for x in a.split(":"))
            hb, mb = (int(x) for x in b.split(":"))
        except ValueError:
            return None
        out.append((ha * 60 + ma, hb * 60 + mb if (hb, mb) != (0, 0) else 24 * 60))
    return out


def _local(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc).astimezone(store_tz())


def conflicts(events: list[Event], parents: dict[int, int | None], hours) -> dict[int, list[str]]:
    """Per event id, Spanish reasons: overlap in the same (or a containing) space, and outside opening hours."""
    def family(sid):  # a space and everything above it
        seen = []
        while sid is not None and sid not in seen:
            seen.append(sid)
            sid = parents.get(sid)
        return seen

    live = [e for e in events if e.status != "cancelled"]
    out: dict[int, list[str]] = {}
    for i, a in enumerate(live):
        for b in live[i + 1:]:
            if a.space_id is None or b.space_id is None or not (a.starts_at < b.ends_at and b.starts_at < a.ends_at):
                continue
            fa, fb = family(a.space_id), family(b.space_id)
            if a.space_id in fb or b.space_id in fa:
                out.setdefault(a.id, []).append(f"Se cruza con «{b.title}» en el mismo espacio")
                out.setdefault(b.id, []).append(f"Se cruza con «{a.title}» en el mismo espacio")
    if hours:
        for e in live:
            s, t = _local(e.starts_at), _local(e.ends_at)
            day = hours[s.weekday()]
            if day is None:
                out.setdefault(e.id, []).append("La tienda está cerrada ese día")
                continue
            start_m = s.hour * 60 + s.minute
            end_m = (t - s.replace(hour=0, minute=0, second=0, microsecond=0)).total_seconds() / 60
            if start_m < day[0] or end_m > day[1]:
                out.setdefault(e.id, []).append(f"Fuera del horario ({day[0] // 60:02d}:{day[0] % 60:02d}–{day[1] // 60:02d}:{day[1] % 60:02d})")
    return out
