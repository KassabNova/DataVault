"""E9 task 7: Wizards locator adapter (recorded page) and the calendar sync."""
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app.events_import import sync, wizards

FIXTURE = Path(__file__).parent / "fixtures" / "wizards" / "store-13279-2026-12-29.html"


def test_parse_recorded_page():
    evs = wizards.parse(FIXTURE.read_text(), "13279")
    assert len(evs) == 15
    first = evs[0]
    # card on the page: "Tue, Dec 29 · 07:00 PM" in Zapopan = 01:00 UTC on Dec 30
    assert first.external_id == "12075544" and first.starts_at == datetime(2026, 12, 30, 1, 0) and first.capacity == 16
    assert first.game_id is None                                   # D&D night
    champs = next(e for e in evs if "Store Champion" in e.title)
    assert champs.game_id == "mtg" and champs.format == "Standard"


def test_shape_change_raises():
    with pytest.raises(wizards.SourceChanged):
        wizards.parse("<html>no data</html>", "13279")
    with pytest.raises(wizards.SourceChanged):
        wizards.parse('<script>streamController.enqueue("[{\\"_1\\":2},\\"x\\",3]");</script>', "13279")


async def test_sync_create_update_cancel_unlink(client, db):
    from sqlalchemy import select
    from app.models.event import Event
    now = datetime(2026, 12, 29, 12, 0)
    evs = wizards.parse(FIXTURE.read_text(), "13279")
    s1 = await sync.apply(db, "wizards", evs, now)
    await db.commit()
    assert s1["created"] == 15
    rows = {e.external_id: e for e in (await db.execute(select(Event).where(Event.source == "wizards"))).scalars()}
    champ = next(e for e in rows.values() if "Store Champion" in e.title)
    assert champ.kind == "tournament" and champ.visibility == "public"
    # second run: one changed time, one gone (twice before it's cancelled), one unlinked by staff
    moved = replace(evs[2], starts_at=evs[2].starts_at + timedelta(hours=1), ends_at=evs[2].ends_at + timedelta(hours=1))
    gone = evs[3].external_id
    unl = rows[evs[4].external_id]
    assert (await client.post(f"/api/v1/events/{unl.id}/unlink")).status_code == 200
    rest = [moved] + [e for e in evs if e.external_id not in (evs[2].external_id, gone)]
    s2 = await sync.apply(db, "wizards", rest, now)
    assert s2["updated"] == 1 and s2["cancelled"] == 0 and s2["skipped_unlinked"] == 1
    s3 = await sync.apply(db, "wizards", rest, now)
    await db.commit()
    assert s3["cancelled"] == 1 and s3["created"] == 0
    await db.refresh(rows[gone])
    assert rows[gone].status == "cancelled"
    # locked fields refuse edits; local fields don't
    e = rows[evs[5].external_id]
    r = await client.patch(f"/api/v1/events/{e.id}", json={"title": "Otro nombre"})
    assert r.status_code == 409
    assert (await client.patch(f"/api/v1/events/{e.id}", json={"description_md": "Trae tu deck", "signup_mode": "list"})).status_code == 200


async def test_job_skips_without_store_id(db):
    from app.jobs.handlers.events_import import EventsImport
    from app.jobs.runner import RunContext, SkipRun
    from app.database import async_session
    with pytest.raises(SkipRun):
        await EventsImport().plan(RunContext(run_id=0, trigger="manual", params={}, session_factory=async_session))
