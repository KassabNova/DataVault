"""E9 task 10 (R8.2): what staff need to know about today's events, for the Dashboard."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.event import Event, EventSpace, PrivateEventRequest
from app.models.tournament import Tournament, TournamentPlayer
from app.services import signups as su
from app.store_time import day_bounds_utc, today


async def today_events(db: AsyncSession) -> dict:
    day = today()
    start, end = day_bounds_utc(day)
    rows = (await db.execute(select(Event).where(Event.starts_at < end, Event.ends_at > start, Event.status != "cancelled")
                             .order_by(Event.starts_at))).scalars().all()
    spaces = dict((await db.execute(select(EventSpace.id, EventSpace.name))).all())
    out = []
    for e in rows:
        item = {"id": e.id, "title": e.title, "kind": e.kind, "starts_at": e.starts_at.isoformat(), "ends_at": e.ends_at.isoformat(),
                "space": spaces.get(e.space_id), "capacity": e.capacity, "visibility": e.visibility, "status": e.status,
                "signup_mode": e.signup_mode, "entry_fee_cents": e.entry_fee_cents}
        t = (await db.execute(select(Tournament).where(Tournament.event_id == e.id))).scalar_one_or_none()
        if t is not None:
            st = dict((await db.execute(select(TournamentPlayer.status, func.count()).where(TournamentPlayer.tournament_id == t.id)
                                        .group_by(TournamentPlayer.status))).all())
            unpaid = 0
            if e.entry_fee_cents:
                unpaid = (await db.execute(select(func.count()).select_from(TournamentPlayer).where(
                    TournamentPlayer.tournament_id == t.id, TournamentPlayer.payment_status == "unpaid",
                    TournamentPlayer.status.in_(("registered", "checked_in", "dropped"))))).scalar() or 0
            item.update(tournament_id=t.id, tournament_status=t.status, signed_up=st.get("registered", 0) + st.get("checked_in", 0) + st.get("dropped", 0),
                        checked_in=st.get("checked_in", 0) + st.get("dropped", 0), waitlist=st.get("waitlist", 0), unpaid=unpaid)
        else:
            c = await su.counts(db, e.id)
            item.update(signed_up=c["signed_up"], waitlist=c["waitlist"])
        out.append(item)
    # The next event after today, so a quiet day still says what's coming.
    nxt = (await db.execute(select(Event).where(Event.starts_at >= end, Event.status == "scheduled")
                            .order_by(Event.starts_at).limit(1))).scalar_one_or_none()
    return {"date": day.isoformat(), "events": out,
            "next": {"id": nxt.id, "title": nxt.title, "starts_at": nxt.starts_at.isoformat()} if nxt else None,
            "pending_private_requests": (await db.execute(select(func.count()).select_from(PrivateEventRequest)
                                                          .where(PrivateEventRequest.status == "new"))).scalar() or 0,
            "tomorrow_count": (await db.execute(select(func.count()).select_from(Event).where(
                Event.starts_at >= end, Event.starts_at < end + timedelta(days=1), Event.status == "scheduled"))).scalar() or 0}
