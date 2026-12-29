"""E2 tasks 2–3: ledger invariants, customer codes/phones, customer API."""
import random

import pytest

from app.models.customer import Customer
from app.services import customers as cust
from app.services import ledger


async def _customer(db, **kw):
    c = Customer(name=kw.get("name", "Ana"), email=kw.get("email", "ana@x.mx"), phone=kw.get("phone"),
                 code=await cust.new_code(db), is_active=True)
    db.add(c)
    await db.flush()
    return c


def test_phone_and_code_normalization():
    for raw in ("33 1234 5678", "+52 33 1234 5678", "523312345678", "+52 1 33 1234 5678", "(33) 1234-5678"):
        assert cust.norm_phone(raw) == "3312345678", raw
    assert cust.norm_phone("") is None
    with pytest.raises(cust.CustomerError):
        cust.norm_phone("123")
    assert cust.norm_code(" c7k-2q ") == "C7K2Q"


async def test_ledger_never_negative_credit_and_reversals(db):
    c = await _customer(db)
    e = await ledger.post(db, c.id, "credit", 50000, "trade_in", ref_type="trade_in", ref_id=1)
    assert e.balance_after_cents == 50000 and c.last_activity_at is not None
    with pytest.raises(ledger.InsufficientCredit):
        await ledger.post(db, c.id, "credit", -60000, "sale_payment")
    pay = await ledger.post(db, c.id, "credit", -20000, "sale_payment", ref_type="sale", ref_id=7)
    await ledger.reverse(db, pay.id)
    assert c.credit_balance_cents == 50000
    earn = await ledger.post(db, c.id, "points", 4538, "sale_earn", ref_type="sale", ref_id=7)
    await ledger.post(db, c.id, "points", -4500, "redeem", ref_type="sale", ref_id=8)
    with pytest.raises(ledger.InsufficientPoints):
        await ledger.post(db, c.id, "points", -100, "redeem")
    await ledger.reverse(db, earn.id, reason="return")  # points already spent: may go negative
    assert c.points_balance_cents == -4500
    half = await ledger.reverse(db, pay.id, fraction=(1, 2))
    assert half.delta_cents == 10000
    with pytest.raises(ledger.LedgerError):
        await ledger.post(db, c.id, "credit", 100, "birthday")
    await ledger.check_balances(db, c.id)


async def test_ledger_invariants_random(db):
    """Random sequences keep balance = Σ entries and credit ≥ 0 (R3.2, R3.3)."""
    rng = random.Random(7)
    customers = [await _customer(db, email=f"c{i}@x.mx") for i in range(3)]
    entries = []
    for _ in range(300):
        c = rng.choice(customers)
        op = rng.random()
        try:
            if op < 0.4:
                entries.append(await ledger.post(db, c.id, "credit", rng.randint(1, 30000), "trade_in"))
            elif op < 0.7:
                entries.append(await ledger.post(db, c.id, "credit", -rng.randint(1, 30000), "sale_payment"))
            elif op < 0.85:
                entries.append(await ledger.post(db, c.id, "points", rng.choice([1, -1]) * rng.randint(1, 5000), "adjustment"))
            elif entries:
                await ledger.reverse(db, rng.choice(entries).id, fraction=(rng.randint(1, 3), 3))
        except ledger.LedgerError:
            pass
    for c in customers:
        await ledger.check_balances(db, c.id)
        assert c.credit_balance_cents >= 0


async def test_customer_api_create_search_edit(client, outbox):
    r = await client.post("/api/v1/customers", json={"name": "Mariana López", "email": "Mariana@Example.mx", "phone": "+52 33 1111 2222"})
    assert r.status_code == 201, r.text
    m = r.json()
    assert len(m["code"]) == 5 and m["phone"] == "3311112222" and m["email"] == "mariana@example.mx"
    assert outbox.messages()[-1]["X-Template"] == "set_password"
    dup = await client.post("/api/v1/customers", json={"name": "Otra", "email": "otra@x.mx", "phone": "33 1111 2222"})
    assert dup.status_code == 422 and "teléfono" in dup.json()["detail"]
    for q in ("mariana", "lópez", "1111 2222", m["code"].lower(), "example.mx"):
        hits = (await client.get("/api/v1/customers", params={"q": q})).json()
        assert hits and hits[0]["id"] == m["id"], q
    e = (await client.patch(f"/api/v1/customers/{m['id']}", json={"birthday_month": 3, "birthday_day": 14,
                                                                  "email": "mariana2@example.mx", "notes": "Juega Riftbound"})).json()
    assert e["birthday_month"] == 3 and e["email"] == "mariana2@example.mx" and e["notes"] == "Juega Riftbound"
    assert outbox.messages()[-1]["To"] == "mariana2@example.mx"


async def test_adjustments_owner_limit_ledger_and_anonymize(client, anon, db):
    from app.services import accounts
    m = (await client.post("/api/v1/customers", json={"name": "Luis", "email": "luis@x.mx"})).json()
    r = await client.post(f"/api/v1/customers/{m['id']}/credit-adjustments", json={"delta_cents": 80000, "note": "saldo de su libreta"})
    assert r.status_code == 200 and r.json()["customer"]["credit_cents"] == 80000
    await accounts.create_staff(db, "E", "emp@s7.mx", "employee", password="clave-larga-123")
    await db.commit()
    tok = (await anon.post("/api/v1/public/auth/login", json={"email": "emp@s7.mx", "password": "clave-larga-123"})).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    assert (await anon.post(f"/api/v1/customers/{m['id']}/credit-adjustments", headers=h,
                            json={"delta_cents": 60000, "note": "mucho"})).status_code == 403
    assert (await anon.post(f"/api/v1/customers/{m['id']}/credit-adjustments", headers=h,
                            json={"delta_cents": -10000, "note": "error de captura"})).status_code == 200
    assert (await client.post(f"/api/v1/customers/{m['id']}/points-adjustments", json={"delta_cents": -100, "note": "x"})).status_code == 422
    led = (await client.get(f"/api/v1/customers/{m['id']}/ledger")).json()
    assert [(e["delta_cents"], e["reason_label"]) for e in led] == [(-10000, "Ajuste"), (80000, "Ajuste")]
    assert led[0]["staff_name"] == "E"
    r = await client.post(f"/api/v1/customers/{m['id']}/anonymize", json={})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "has_balance"
    gone = (await client.post(f"/api/v1/customers/{m['id']}/anonymize", json={"confirm_balance": True})).json()
    assert gone["anonymized"] and gone["email"].startswith("deleted-") and gone["credit_cents"] == 70000
    assert (await client.get("/api/v1/customers", params={"q": "luis"})).json() == []
