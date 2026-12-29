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


async def generate(db: AsyncSession, s: EventSeries, now: datetime | None = None) -> int:
    """Create missing future instances; refresh future untouched ones."""
    if not s.active:
        return 0
    now = now or datetime.utcnow()
    existing = {e.starts_at: e for e in (await db.execute(select(Event).where(Event.series_id == s.id,
                                                                              Event.starts_at >= now))).scalars()}
    created = 0
    for d in instances(s, today(), s.generate_weeks):
        start = to_utc(d, s.start_time)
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
               starts_at=e.starts_at.isoformat(), ends_at=e.ends_at.isoformat(), signed_up=signed)
    return out
