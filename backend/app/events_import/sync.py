"""Apply an external source's events to the calendar (E9 R5.3–R5.5).

- New external event → new public event linked by (source, external_id), with the imported fields locked.
- Changed (payload hash) → locked fields updated; local fields (cover, description, sign-up, capacity, space) untouched.
- Missing from 2 consecutive runs (and not started yet) → the event is cancelled, never deleted.
- An event staff «desvinculó» keeps its external row, so the import doesn't recreate it.
A SourceChanged / network error is raised before anything is written."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime

from sqlalchemy import select

from app.models.event import Event, ExternalEvent

LOCKED = ["title", "starts_at", "ends_at", "format", "entry_fee_cents"]


def _kind(x) -> str:
    t = (x.title or "").lower()
    if "prerelease" in t or "presentación" in t or "pre-release" in t:
        return "release"
    if (x.raw.get("rulesEnforcementLevel") or "CASUAL") == "CASUAL" and (x.format or "").lower() not in ("standard", "pioneer", "modern"):
        return "casual"
    return "tournament"


def _hash(x) -> str:
    return hashlib.sha1(json.dumps([x.title, x.starts_at.isoformat(), x.ends_at.isoformat(), x.format, x.fee_cents, x.capacity,
                                    x.description], ensure_ascii=False).encode()).hexdigest()


async def apply(db, source: str, items: list, now: datetime | None = None) -> dict:
    now = now or datetime.utcnow()
    stats = {"created": 0, "updated": 0, "unchanged": 0, "cancelled": 0, "skipped_unlinked": 0}
    seen = set()
    for x in items:
        seen.add(x.external_id)
        h = _hash(x)
        row = (await db.execute(select(ExternalEvent).where(ExternalEvent.source == source, ExternalEvent.external_id == x.external_id))).scalar_one_or_none()
        ev = (await db.execute(select(Event).where(Event.source == source, Event.external_id == x.external_id))).scalar_one_or_none()
        new_row = row is None
        if new_row:
            row = ExternalEvent(source=source, external_id=x.external_id, payload="{}", hash="", first_seen_at=now)
            db.add(row)
        changed = row.hash != h
        row.payload, row.hash, row.last_seen_at, row.gone_at, row.missing_runs = json.dumps({**x.raw, "url": x.url}, ensure_ascii=False), h, now, None, 0
        if ev is None:
            if not new_row:
                stats["skipped_unlinked"] += 1     # staff unlinked (or deleted) it: leave it alone
                continue
            db.add(Event(kind=_kind(x), game_id=x.game_id, title=x.title, format=x.format, starts_at=x.starts_at, ends_at=x.ends_at,
                         status="scheduled", visibility="public", signup_mode="none", capacity=x.capacity, entry_fee_cents=x.fee_cents,
                         summary=x.description, source=source, external_id=x.external_id, external_locked_fields=json.dumps(LOCKED),
                         edited_by_hand=True))
            stats["created"] += 1
        elif changed:
            ev.title, ev.format, ev.starts_at, ev.ends_at, ev.entry_fee_cents = x.title, x.format, x.starts_at, x.ends_at, x.fee_cents
            if ev.status == "cancelled" and x.starts_at > now:
                ev.status = "scheduled"           # back on the locator
            stats["updated"] += 1
        else:
            stats["unchanged"] += 1
    # gone from the source
    for row in (await db.execute(select(ExternalEvent).where(ExternalEvent.source == source, ExternalEvent.gone_at.is_(None)))).scalars():
        if row.external_id in seen:
            continue
        ev = (await db.execute(select(Event).where(Event.source == source, Event.external_id == row.external_id))).scalar_one_or_none()
        if ev is not None and ev.starts_at <= now:
            row.gone_at = now                     # it happened; the locator just stopped listing it
            continue
        row.missing_runs = (row.missing_runs or 0) + 1
        if row.missing_runs >= 2:
            row.gone_at = now
            if ev is not None and ev.status == "scheduled":
                ev.status = "cancelled"
                stats["cancelled"] += 1
    await db.flush()
    return stats
