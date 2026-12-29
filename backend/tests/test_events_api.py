"""E9 tasks 2–3: series instances and the events API."""
from datetime import date, datetime, timedelta

from app.models.event import EventSeries
from app.services import events as ev


def test_instances_weekly_every_n_and_monthly_and_dst_safe():
    s = EventSeries(weekday=4, rule="weekly", interval=1, start_time="19:00", generate_weeks=8, title="x")
    d = ev.instances(s, date(2026, 12, 29), 4)
    assert d == [date(2027, 1, 1), date(2027, 1, 8), date(2027, 1, 15), date(2027, 1, 22)]
    s2 = EventSeries(weekday=0, rule="every_n_weeks", interval=2, start_time="18:00", starts_on=date(2027, 1, 4), title="x")
    assert ev.instances(s2, date(2027, 1, 1), 6) == [date(2027, 1, 4), date(2027, 1, 18), date(2027, 2, 1)]
    s3 = EventSeries(weekday=5, rule="monthly_nth_weekday", nth=1, start_time="12:00", title="x")
    assert ev.instances(s3, date(2027, 1, 1), 9) == [date(2027, 1, 2), date(2027, 2, 6)]
    assert ev.to_utc(date(2027, 1, 1), "19:00") == datetime(2027, 1, 2, 1, 0)  # CDMX is UTC−6 all year


async def test_series_generate_public_list_detail_ics_and_visibility(client, anon):
    r = (await client.post("/api/v1/event-series", json={"title": "Riftbound viernes", "weekday": 4, "start_time": "19:00",
                                                          "game_id": "riftbound", "entry_fee_cents": 10000, "space_id": 3, "capacity": 16})).json()
    assert r["created_events"] >= 7
    public = (await anon.get("/api/v1/public/events")).json()
    mine = [e for e in public if e["series_id"] == r["id"]]
    assert mine and mine[0]["space_name"] == "Zona de juego B" and mine[0]["signed_up"] == 0
    priv = (await client.post("/api/v1/events", json={"title": "Cumpleaños Pérez", "kind": "private", "visibility": "private",
                                                       "starts_at": (datetime.utcnow() + timedelta(days=3)).isoformat()})).json()
    assert all(e["id"] != priv["id"] for e in (await anon.get("/api/v1/public/events")).json())
    assert (await anon.get(f"/api/v1/public/events/{priv['id']}")).status_code == 404
    d = (await anon.get(f"/api/v1/public/events/{mine[0]['id']}")).json()
    assert d["title"] == "Riftbound viernes" and d["tournament"] is None
    # editing one instance protects it from the series; cancelling shows in iCal
    await client.patch(f"/api/v1/events/{mine[0]['id']}", json={"status": "cancelled"})
    await client.patch(f"/api/v1/event-series/{r['id']}", json={"title": "Riftbound FNM", "weekday": 4, "start_time": "19:00"})
    after = {e["id"]: e for e in (await client.get("/api/v1/events")).json()}
    assert after[mine[0]["id"]]["title"] == "Riftbound viernes" and after[mine[1]["id"]]["title"] == "Riftbound FNM"
    ics = (await anon.get("/api/v1/public/events/calendar.ics")).text
    assert ics.startswith("BEGIN:VCALENDAR") and "STATUS:CANCELLED" in ics and "Cumplea" not in ics
    assert len((await anon.get("/api/v1/public/events/spaces")).json()) == 3
    assert (await client.post("/api/v1/events", json={"title": "x", "starts_at": "2027-01-01T10:00:00", "ends_at": "2027-01-01T09:00:00"})).status_code == 422


def _at(days: int, hh: int, mm: int = 0) -> str:
    """Store-local wall time `days` from today, as the naive-UTC ISO string the API takes."""
    from app.store_time import today
    return ev.to_utc(today() + timedelta(days=days), f"{hh:02d}:{mm:02d}").isoformat()


def test_parse_open_hours():
    h = ev.parse_open_hours("12:00-22:00,12:00-22:00,12:00-22:00,12:00-22:00,12:00-23:00,11:00-00:00,cerrado")
    assert h[0] == (720, 1320) and h[5] == (660, 1440) and h[6] is None
    assert ev.parse_open_hours("") is None and ev.parse_open_hours("12:00-22:00") is None and ev.parse_open_hours("a,b,c,d,e,f,g") is None


async def test_staff_calendar_flags_space_overlap_and_hours(client):
    a = (await client.post("/api/v1/events", json={"title": "Magic A", "starts_at": _at(3, 18), "ends_at": _at(3, 21), "space_id": 2})).json()
    full = (await client.post("/api/v1/events", json={"title": "Cumple", "kind": "private", "visibility": "private",
                                                       "starts_at": _at(3, 20), "ends_at": _at(3, 22), "space_id": 1})).json()
    b = (await client.post("/api/v1/events", json={"title": "Rift B", "starts_at": _at(3, 22), "ends_at": _at(3, 23), "space_id": 3})).json()
    rows = {e["id"]: e for e in (await client.get("/api/v1/events")).json()}
    assert any("Cumple" in c for c in rows[a["id"]]["conflicts"])          # A is inside the whole play area
    assert any("Magic A" in c for c in rows[full["id"]]["conflicts"])
    assert rows[b["id"]]["conflicts"] == []                                # touching ends don't overlap; no hours set
    r = await client.patch("/api/v1/admin/settings/events_open_hours", json={"value": ",".join(["12:00-22:00"] * 7)}); assert r.status_code == 200
    rows = {e["id"]: e for e in (await client.get("/api/v1/events")).json()}
    assert any("Fuera del horario" in c for c in rows[b["id"]]["conflicts"])
    meta = (await client.get("/api/v1/events/calendar-meta")).json()
    assert meta["open_hours"][0] == [720, 1320] and len(meta["spaces"]) == 3
    await client.patch(f"/api/v1/events/{full['id']}", json={"status": "cancelled"})   # cancelled events don't conflict
    rows = {e["id"]: e for e in (await client.get("/api/v1/events")).json()}
    assert rows[a["id"]]["conflicts"] == []


async def test_this_and_following_splits_the_series(client):
    from app.store_time import today
    wd = (today() + timedelta(days=2)).weekday()
    r = (await client.post("/api/v1/event-series", json={"title": "Lorcana", "weekday": wd, "start_time": "18:00", "space_id": 2})).json()
    evs = sorted([e for e in (await client.get("/api/v1/events")).json() if e["series_id"] == r["id"]], key=lambda e: e["starts_at"])
    assert len(evs) >= 5
    first, third = evs[0], evs[2]
    # move the third one hour later and rename it, for it and all after it
    later = (datetime.fromisoformat(third["starts_at"]) + timedelta(hours=1)).isoformat()
    out = (await client.post(f"/api/v1/events/{third['id']}/following", json={"title": "Lorcana liga", "starts_at": later})).json()
    assert out["moved_events"] == len(evs) - 2 and out["series_id"] != r["id"]
    now = {e["id"]: e for e in (await client.get("/api/v1/events")).json()}
    assert now[first["id"]]["title"] == "Lorcana" and now[first["id"]]["series_id"] == r["id"]
    assert now[third["id"]]["title"] == "Lorcana liga" and now[third["id"]]["starts_at"] == later   # same row kept
    assert now[evs[-1]["id"]]["title"] == "Lorcana liga"
    series = {s["id"]: s for s in (await client.get("/api/v1/event-series")).json()}
    assert series[out["series_id"]]["start_time"] == "19:00"
    ours = [e for e in now.values() if e["series_id"] in (r["id"], out["series_id"])]
    assert len(ours) == len(evs)                                            # no duplicates at the old time


async def test_changing_series_time_does_not_duplicate(client):
    from app.store_time import today
    wd = (today() + timedelta(days=2)).weekday()
    r = (await client.post("/api/v1/event-series", json={"title": "Pokémon", "weekday": wd, "start_time": "17:00"})).json()
    n = len([e for e in (await client.get("/api/v1/events")).json() if e["series_id"] == r["id"]])
    await client.patch(f"/api/v1/event-series/{r['id']}", json={"title": "Pokémon", "weekday": wd, "start_time": "18:00"})
    after = [e for e in (await client.get("/api/v1/events")).json() if e["series_id"] == r["id"]]
    assert len(after) == n and all(e["status"] == "scheduled" for e in after)
