"""E9 task 6: list sign-ups, waiting list, cancel, attended, reminders, Mis eventos."""
from datetime import datetime, timedelta

from sqlalchemy import update

from app.models.event import Event

PW = "una-clave-segura"


async def _customer(client, name, email):
    r = await client.post("/api/v1/public/auth/register", headers={"Authorization": ""},
                          json={"name": name, "email": email, "password": PW, "accept_terms": True})
    return {"Authorization": f"Bearer {r.json()['token']}"}


async def _event(client, **kw):
    body = {"title": "Commander casual", "kind": "casual", "signup_mode": "list", "capacity": 2,
            "starts_at": (datetime.utcnow() + timedelta(days=3)).isoformat(), **kw}
    return (await client.post("/api/v1/events", json=body)).json()


async def test_signup_waitlist_cancel_promotes(client, anon, outbox):
    e = await _event(client)
    ana = await _customer(client, "Ana", "ana@x.mx")
    beto = await _customer(client, "Beto", "beto@x.mx")
    caro = await _customer(client, "Caro", "caro@x.mx")
    assert (await anon.post(f"/api/v1/public/events/{e['id']}/signup")).status_code == 401
    assert (await anon.post(f"/api/v1/public/events/{e['id']}/signup", headers=ana)).json()["status"] == "signed_up"
    assert (await anon.post(f"/api/v1/public/events/{e['id']}/signup", headers=ana)).json()["status"] == "signed_up"  # idempotent
    await anon.post(f"/api/v1/public/events/{e['id']}/signup", headers=beto)
    r = (await anon.post(f"/api/v1/public/events/{e['id']}/signup", headers=caro)).json()
    assert r["status"] == "waitlist" and r["signed_up"] == 2 and r["waitlist"] == 1
    assert outbox.messages()[-1]["To"] == "caro@x.mx" and "espera" in outbox.messages()[-1]["Subject"]
    d = (await anon.get(f"/api/v1/public/events/{e['id']}", headers=caro)).json()
    assert d["my_signup"] == "waitlist" and d["signup_open"] and d["signed_up"] == 2
    assert (await anon.get(f"/api/v1/public/events/{e['id']}")).json()["my_signup"] is None
    # Ana cancels: Caro gets the seat and an email
    assert (await anon.delete(f"/api/v1/public/events/{e['id']}/signup", headers=ana)).json()["signed_up"] == 2
    assert (await anon.get(f"/api/v1/public/events/{e['id']}", headers=caro)).json()["my_signup"] == "signed_up"
    assert outbox.messages()[-1]["To"] == "caro@x.mx" and outbox.messages()[-1]["X-Template"] == "event_spot"
    # Ana signs up again: back of the line
    assert (await anon.post(f"/api/v1/public/events/{e['id']}/signup", headers=ana)).json()["status"] == "waitlist"
    mine = (await anon.get("/api/v1/public/events/mine", headers=caro)).json()
    assert [x["signup_status"] for x in mine["upcoming"]] == ["signed_up"]


async def test_no_online_signup_for_tournament_private_or_past(client, anon, db):
    ana = await _customer(client, "Ana", "ana@x.mx")
    t = await _event(client, signup_mode="tournament")
    assert (await anon.post(f"/api/v1/public/events/{t['id']}/signup", headers=ana)).status_code == 409
    p = await _event(client, visibility="private", kind="private")
    assert (await anon.post(f"/api/v1/public/events/{p['id']}/signup", headers=ana)).status_code == 404
    old = await _event(client)
    await db.execute(update(Event).where(Event.id == old["id"]).values(starts_at=datetime.utcnow() - timedelta(hours=1)))
    await db.commit()
    assert (await anon.post(f"/api/v1/public/events/{old['id']}/signup", headers=ana)).status_code == 409


async def test_staff_list_add_guest_attended_capacity_and_cancel_mail(client, anon, outbox):
    e = await _event(client, capacity=1)
    ana = await _customer(client, "Ana", "ana@x.mx")
    beto = await _customer(client, "Beto", "beto@x.mx")
    await anon.post(f"/api/v1/public/events/{e['id']}/signup", headers=ana)
    await anon.post(f"/api/v1/public/events/{e['id']}/signup", headers=beto)
    g = (await client.post(f"/api/v1/events/{e['id']}/signups", json={"guest_name": "Primo de Ana"})).json()
    assert g["status"] == "waitlist" and g["name"] == "Primo de Ana"
    lst = (await client.get(f"/api/v1/events/{e['id']}/signups")).json()
    assert [r["status"] for r in lst["rows"]] == ["signed_up", "waitlist", "waitlist"] and lst["rows"][0]["name"] == "Ana"
    await client.patch(f"/api/v1/event-signups/{lst['rows'][0]['id']}", json={"status": "attended"})
    await client.patch(f"/api/v1/events/{e['id']}", json={"capacity": 2})     # one more seat: Beto moves up
    lst = (await client.get(f"/api/v1/events/{e['id']}/signups")).json()
    assert [(r["name"], r["status"]) for r in lst["rows"]] == [("Ana", "attended"), ("Beto", "signed_up"), ("Primo de Ana", "waitlist")]
    n = len(outbox.messages())
    await client.patch(f"/api/v1/events/{e['id']}", json={"status": "cancelled"})
    sent = {m["To"] for m in outbox.messages()[n:] if m["X-Template"] == "event_cancelled"}
    assert sent == {"beto@x.mx"}          # attended Ana isn't emailed; the guest has no email


async def test_reminders_day_before_once(client, anon, outbox, db):
    from app.services import events as evsvc
    from app.services import signups
    from app.store_time import today
    tomorrow = evsvc.to_utc(today() + timedelta(days=1), "18:00").isoformat()
    e = await _event(client, starts_at=tomorrow)
    later = await _event(client, title="Otro", starts_at=evsvc.to_utc(today() + timedelta(days=4), "18:00").isoformat())
    ana = await _customer(client, "Ana", "ana@x.mx")
    await anon.post(f"/api/v1/public/events/{e['id']}/signup", headers=ana)
    await anon.post(f"/api/v1/public/events/{later['id']}/signup", headers=ana)
    assert await signups.send_reminders(db) == 1
    await db.commit()
    assert outbox.messages()[-1]["X-Template"] == "event_reminder" and "Mañana" in outbox.messages()[-1]["Subject"]
    assert await signups.send_reminders(db) == 0
