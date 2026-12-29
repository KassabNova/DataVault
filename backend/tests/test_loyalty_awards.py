"""E2 tasks 6, 8, 9: birthday and tournament awards, re-engagement, liability."""
from datetime import datetime, timedelta

from sqlalchemy import update

from app.loyalty import reengagement as re_
from app.models.customer import Customer
from app.services import ledger
from app.store_time import today
from tests.test_shifts_returns import pay, sku


async def _m(client, **kw):
    return (await client.post("/api/v1/customers", json={"name": "Mariana López", "email": kw.get("email", "m@x.mx")})).json()


async def test_birthday_once_a_year_and_tournament_awards(client, db):
    m = await _m(client)
    await client.patch(f"/api/v1/customers/{m['id']}", json={"birthday_month": today().month, "birthday_day": 1})
    coke = await sku(client, category_id="drink", name="Coca", shelf_price_cents=2500, quantity=9)
    for _ in range(2):
        r = await client.post("/api/v1/sales", json={"customer_id": m["id"], "lines": [{"sku_id": coke["id"]}], "payments": [pay(2500, "card")]})
        assert r.status_code == 201
    led = (await client.get(f"/api/v1/customers/{m['id']}/ledger")).json()
    assert [e["reason"] for e in led].count("birthday") == 1
    a = (await client.post("/api/v1/loyalty/tournament-attendance", json={"customer_id": m["id"], "tournament_id": 5})).json()
    again = (await client.post("/api/v1/loyalty/tournament-attendance", json={"customer_id": m["id"], "tournament_id": 5})).json()
    assert a["awarded_cents"] == 1000 and again["awarded_cents"] == 0
    p = (await client.post("/api/v1/loyalty/tournament-prize", json={"customer_id": m["id"], "tournament_id": 5, "amount_cents": 20000})).json()
    assert p["customer"]["credit_cents"] == 20000
    await ledger.check_balances(db, m["id"])


def test_step_selection():
    assert re_.steps("60, 120,180,x,0") == [60, 120, 180]
    assert re_.step_due(59, [60, 120, 180], set()) is None
    assert re_.step_due(61, [60, 120, 180], set()) == 60
    assert re_.step_due(61, [60, 120, 180], {60}) is None
    assert re_.step_due(400, [60, 120, 180], {60}) == 180  # no backlog: only the latest due
    assert re_.step_due(400, [60, 120, 180], {60, 180}) is None


async def test_reengagement_sends_each_step_once_resets_and_unsubscribes(client, anon, db, outbox):
    m = await _m(client)
    other = await _m(client, email="o@x.mx")  # not opted in
    await client.patch(f"/api/v1/customers/{m['id']}", json={"marketing_opt_in": True})
    await client.post(f"/api/v1/customers/{m['id']}/points-adjustments", json={"delta_cents": 4500, "note": "saldo"})
    start = datetime.utcnow() - timedelta(days=61)
    await db.execute(update(Customer).values(last_activity_at=start, created_at=start))
    await db.commit()
    assert (await re_.run(db))["sent"] == 1
    assert (await re_.run(db))["sent"] == 0
    await db.commit()
    msg = outbox.messages()[-1]
    body = msg.get_body(("plain",)).get_content()
    assert msg["To"] == "m@x.mx" and msg["X-Template"] == "reengagement" and "45" in body and "/baja?t=" in body
    assert await re_.run(db, now=datetime.utcnow() + timedelta(days=60)) == {"checked": 1, "sent": 1, "failed": 0}  # 120 step
    await db.commit()
    await db.execute(update(Customer).where(Customer.id == m["id"]).values(last_activity_at=datetime.utcnow() - timedelta(days=70)))
    await db.commit()
    assert (await re_.run(db))["sent"] == 1  # new quiet period: 60 again
    await db.commit()
    token = body.split("/baja?t=")[1].split()[0]
    assert (await anon.post("/api/v1/public/unsubscribe", json={"t": token})).json()["name"] == "Mariana"
    assert (await anon.post("/api/v1/public/unsubscribe", json={"t": token[:-1] + "0"})).status_code == 400
    assert not (await client.get(f"/api/v1/customers/{m['id']}")).json()["marketing_opt_in"]
    assert other["id"]


async def test_liability_and_rollforward(client):
    m = await _m(client)
    await client.post(f"/api/v1/customers/{m['id']}/credit-adjustments", json={"delta_cents": 30000, "note": "migración"})
    await client.post("/api/v1/loyalty/tournament-prize", json={"customer_id": m["id"], "tournament_id": 1, "amount_cents": 10000})
    await client.post("/api/v1/shifts", json={"opening_cash_cents": 0})
    coke = await sku(client, category_id="drink", name="Coca", shelf_price_cents=2500, quantity=9)
    await client.post("/api/v1/sales", json={"customer_id": m["id"], "lines": [{"sku_id": coke["id"]}], "payments": [pay(2500, "store_credit")]})
    t = (await client.get("/api/v1/admin/reports/liability")).json()
    assert t["credit"] == {"outstanding_cents": 37500, "customers": 1, "negative_cents": 0}
    r = (await client.get("/api/v1/admin/reports/liability/rollforward")).json()
    c = r["credit"]
    assert (c["opening_cents"], c["adjustments_cents"], c["issued"], c["used"], c["closing_cents"]) == \
        (0, 30000, {"tournament_prize": 10000}, {"sale_payment": -2500}, 37500)
    csv = (await client.get("/api/v1/admin/reports/liability/rollforward.csv")).text
    assert "Premio de torneo,100.00" in csv and "Saldo final,375.00" in csv
    assert (await client.get("/api/v1/admin/reports/liability/rollforward", params={"month": "2026-13"})).status_code == 422


async def test_mi_cuenta_balances_history_qr_and_terms(anon, client):
    r = await anon.post("/api/v1/public/auth/register", json={"name": "Ana", "email": "ana@x.mx", "password": "clave-larga-123", "accept_terms": True})
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    me = (await anon.get("/api/v1/public/me/loyalty", headers=h)).json()
    await client.post(f"/api/v1/customers/{me['id']}/points-adjustments", json={"delta_cents": 5000, "note": "bienvenida"})
    me = (await anon.get("/api/v1/public/me/loyalty", headers=h)).json()
    assert me["points"] == 50 and me["qr_svg"].startswith("<svg") and len(me["code"]) == 5
    assert me["history"][0]["reason"] == "Ajuste" and me["history"][0]["note"] is None  # staff notes stay private
    assert (await anon.patch("/api/v1/public/me/loyalty", headers=h, json={"marketing_opt_in": True, "birthday_month": 5,
                                                                          "birthday_day": 4, "accept_terms": True})).status_code == 200
    d = (await client.get(f"/api/v1/customers/{me['id']}")).json()
    assert d["marketing_opt_in"] and d["birthday_month"] == 5 and d["privacy_accepted_at"]
    anon.cookies.clear()
    assert (await anon.get("/api/v1/public/me/loyalty")).status_code == 401
    t = (await anon.get("/api/v1/public/loyalty/terms")).json()
    assert "no vencen" in t["terms"] and t["version"]


async def test_register_requires_terms_and_records_version(anon, db):
    body = {"name": "Leo", "email": "leo@x.mx", "password": "clave-larga-123"}
    r = await anon.post("/api/v1/public/auth/register", json=body)
    assert r.status_code == 422 and "privacidad" in r.json()["detail"]
    assert (await anon.post("/api/v1/public/auth/register", json={**body, "accept_terms": True})).status_code in (200, 201)
    from sqlalchemy import select
    c = (await db.execute(select(Customer).where(Customer.email == "leo@x.mx"))).scalar_one()
    assert c.privacy_accepted_at and c.terms_version_accepted
