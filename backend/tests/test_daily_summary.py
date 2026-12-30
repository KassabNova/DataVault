"""E9 task 10: today's events on the Dashboard."""
from datetime import datetime, timedelta

from app.store_time import day_bounds_utc, today


async def test_dashboard_events_today(client):
    start, end = day_bounds_utc(today())
    mid = start + (end - start) / 2
    lst = (await client.post("/api/v1/events", json={"title": "Noche de Lorcana", "kind": "casual", "signup_mode": "list", "capacity": 8,
                                                     "starts_at": mid.isoformat(), "ends_at": (mid + timedelta(hours=2)).isoformat()})).json()
    await client.post(f"/api/v1/events/{lst['id']}/signups", json={"guest_name": "Ana"})
    t = (await client.post("/api/v1/tournaments", json={"name": "Riftbound hoy", "game_id": "riftbound", "entry_fee_cents": 10000})).json()
    for n, ci in (("A", True), ("B", False)):
        await client.post(f"/api/v1/tournaments/{t['id']}/players", json={"name": n, "check_in": ci})
    await client.post("/api/v1/events", json={"title": "Mañana", "kind": "casual", "starts_at": (end + timedelta(hours=20)).isoformat(),
                                              "ends_at": (end + timedelta(hours=22)).isoformat()})
    d = (await client.get("/api/v1/dashboard")).json()["events_today"]
    by = {e["title"]: e for e in d["events"]}
    assert by["Noche de Lorcana"]["signed_up"] == 1 and by["Noche de Lorcana"]["capacity"] == 8
    rt = next(e for e in d["events"] if e.get("tournament_id") == t["id"])
    assert (rt["signed_up"], rt["checked_in"], rt["unpaid"]) == (2, 1, 2)
    assert d["date"] == today().isoformat() and d["pending_private_requests"] is None
    assert d["tomorrow_count"] >= 1 and d["next"] is not None or datetime.utcnow() >= end
