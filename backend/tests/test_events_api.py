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
