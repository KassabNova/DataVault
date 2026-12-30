"""E9 task 9: private event requests (customer → staff accept / propose / decline)."""
from datetime import timedelta

from app.store_time import today
from tests.test_customer_accounts import _register


async def test_private_event_lifecycle(client, anon, outbox, db):
    from app.models.event import Event
    info = (await anon.get("/api/v1/public/events/private/info")).json()
    zone_a = next(s for s in info["spaces"] if s["capacity"] == 8)
    assert info["included"] and info["rules"]
    tok = await _register(client, "Ana Fiesta", "ana.f@x.mx")
    me = {"Authorization": f"Bearer {tok}"}
    day = (today() + timedelta(days=10)).isoformat()
    req = {"date": day, "start_time": "15:00", "hours": 3, "people": 6, "space_id": zone_a["id"], "occasion": "Cumpleaños de Leo"}
    assert (await anon.post("/api/v1/public/events/private", json=req)).status_code == 401
    assert (await client.post("/api/v1/public/events/private", json={**req, "people": 12}, headers=me)).status_code == 422   # zone A seats 8
    assert (await client.post("/api/v1/public/events/private", json={**req, "date": today().isoformat()}, headers=me)).status_code == 422
    r = (await client.post("/api/v1/public/events/private", json=req, headers=me)).json()
    assert r["status"] == "new" and any("Recibimos" in m["Subject"] for m in outbox.messages())
    assert (await client.get("/api/v1/dashboard")).json()["events_today"]["pending_private_requests"] == 1
    # staff: a public event already in the whole play area at that time → accepting zone A clashes
    whole = next(s for s in info["spaces"] if s["capacity"] == 24)
    from datetime import datetime
    from app.services.private_events import bounds
    from app.models.event import PrivateEventRequest
    start, end = bounds(PrivateEventRequest(date=datetime.fromisoformat(day).date(), start_time="15:00", hours=3))
    await client.post("/api/v1/events", json={"title": "Torneo grande", "kind": "casual", "space_id": whole["id"],
                                              "starts_at": start.isoformat(), "ends_at": end.isoformat()})
    inbox = (await client.get("/api/v1/private-event-requests")).json()
    assert inbox[0]["conflicts"] and inbox[0]["contact_email"] == "ana.f@x.mx"
    assert (await client.post(f"/api/v1/private-event-requests/{r['id']}", json={"action": "accept"})).status_code == 409
    # propose the next day; the customer accepts it from Mi cuenta → private event created
    nxt = (today() + timedelta(days=11)).isoformat()
    p = (await client.post(f"/api/v1/private-event-requests/{r['id']}", json={"action": "propose", "date": nxt, "start_time": "16:00", "reply": "El sábado está lleno"})).json()
    assert p["status"] == "proposed" and any("Te proponemos" in m["Subject"] for m in outbox.messages())
    ok = (await client.post(f"/api/v1/public/events/private/{r['id']}/accept-proposal", headers=me)).json()
    assert ok["status"] == "accepted" and ok["event_id"]
    ev = await db.get(Event, ok["event_id"])
    assert ev.visibility == "private" and ev.capacity == 6 and ev.kind == "private"
    assert (await anon.get(f"/api/v1/public/events/{ok['event_id']}")).status_code == 404            # never public
    assert all(e["id"] != ok["event_id"] for e in (await anon.get("/api/v1/public/events")).json())
    mine = (await client.get("/api/v1/public/events/private/mine", headers=me)).json()
    assert mine[0]["status"] == "accepted" and "contact_email" not in mine[0]
    # customer cancels → the event is cancelled too
    assert (await client.post(f"/api/v1/public/events/private/{r['id']}/cancel", headers=me)).json()["status"] == "cancelled"
    await db.refresh(ev)
    assert ev.status == "cancelled"
    # decline path
    r2 = (await client.post("/api/v1/public/events/private", json={**req, "date": nxt}, headers=me)).json()
    d = (await client.post(f"/api/v1/private-event-requests/{r2['id']}", json={"action": "decline", "reply": "Cerramos ese día"})).json()
    assert d["status"] == "declined" and (await client.post(f"/api/v1/private-event-requests/{r2['id']}", json={"action": "accept"})).status_code == 409
    assert (await anon.get("/api/v1/private-event-requests")).status_code == 401
