"""E12 task 2: table reservations (heads-up, 15 min hold, linked to ludoteca visits)."""
from datetime import datetime, timedelta

from app.models.library import LibraryVisit, TableReservation
from app.services import tables
from app.store_time import today

PW = "una-clave-segura"


async def _cust(anon, email="t@x.mx"):
    r = await anon.post("/api/v1/public/auth/register", json={"name": "Tere", "email": email, "password": PW, "accept_terms": True})
    anon.cookies.clear()
    return {"Authorization": f"Bearer {r.json()['token']}"}


async def test_book_list_cancel_arrive_and_stats(anon, client, db):
    me = await _cust(anon)
    d = (today() + timedelta(days=3)).isoformat()
    r = await anon.post("/api/v1/public/library/tables", json={"day": d, "start_time": "17:00", "hours": 3, "people": 4, "note": "Catan"}, headers=me)
    assert r.status_code == 201 and r.json()["status"] == "booked"
    again = await anon.post("/api/v1/public/library/tables", json={"day": d, "start_time": "17:00", "hours": 2, "people": 5}, headers=me)
    assert again.json()["id"] == r.json()["id"] and again.json()["people"] == 5            # same slot: updated
    for bad in ({"day": d, "start_time": "25:00"}, {"day": (today() - timedelta(days=1)).isoformat(), "start_time": "17:00"},
                {"day": d, "start_time": "17:00", "people": 0}):
        assert (await anon.post("/api/v1/public/library/tables", json=bad, headers=me)).status_code in (400, 422)
    pub = (await anon.get("/api/v1/public/library/tables")).json()
    assert next(x for x in pub["days"] if x["day"] == d)["tables"] == 1 and pub["mine"] == [] and pub["hold_minutes"] == 15
    assert len((await anon.get("/api/v1/public/library/tables", headers=me)).json()["mine"]) == 1
    assert (await anon.delete(f"/api/v1/public/library/tables/{r.json()['id']}", headers=me)).status_code == 204
    assert (await db.get(TableReservation, r.json()["id"])).status == "cancelled"
    # today: arrives → a visit is opened and linked; a second one expires after 15 minutes
    now_local = datetime.now().strftime("%H:%M")
    a = TableReservation(customer_id=1, day=today(), start_time="00:00", hours=2, people=3)
    db.add(a)
    await db.commit()
    from app.models.customer import Customer
    cid = (await db.execute(__import__("sqlalchemy").select(Customer.id))).scalars().first()
    a.customer_id = cid
    await db.commit()
    arr = (await client.post(f"/api/v1/library/tables/{a.id}/arrive", json={"table_label": "Mesa 2"})).json()
    v = await db.get(LibraryVisit, arr["visit_id"])
    assert arr["status"] == "arrived" and v.customer_id == cid and v.people == 3 and v.table_label == "Mesa 2"
    late = TableReservation(customer_id=cid, day=today(), start_time="00:00", hours=1, people=2)
    db.add(late)
    await db.commit()
    # from 00:00 to 00:15 store time the 00:00 booking is still inside its hold, so look 16 minutes ahead
    assert await tables.expire(db, datetime.utcnow() + timedelta(minutes=16)) >= 1
    await db.commit()
    assert (await db.get(TableReservation, late.id)).status == "no_show"
    staff = (await client.get("/api/v1/library/tables")).json()
    assert {x["status"] for x in staff} >= {"arrived", "no_show"} and staff[0]["customer_name"] == "Tere"
    s = (await client.get("/api/v1/library/tables/stats")).json()
    assert s["arrived"] == 1 and s["no_show"] == 1 and s["show_rate_pct"] == 50
    assert now_local
