"""E1 tasks 6–7: returns and cash drawer shifts."""
from datetime import datetime, timedelta

import pytest
from sqlalchemy import update

from app.models.sale import Sale


async def sku(client, **body):
    r = await client.post("/api/v1/skus", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def pay(amount, method="cash", **kw):
    return {"method": method, "amount_cents": amount, **kw}


async def sell(client, lines, payments, **kw):
    r = await client.post("/api/v1/sales", json={"lines": lines, "payments": payments, **kw})
    assert r.status_code == 201, r.text
    return r.json()


async def test_cash_needs_an_open_shift_card_does_not(client):
    coke = await sku(client, category_id="drink", name="Coca", shelf_price_cents=2500, quantity=5)
    r = await client.post("/api/v1/sales", json={"lines": [{"sku_id": coke["id"]}], "payments": [pay(2500)]})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "no_open_shift"
    await sell(client, [{"sku_id": coke["id"]}], [pay(2500, "card", reference="4242")])


async def test_shift_expected_cash_movements_close_and_report(client):
    assert (await client.get("/api/v1/shifts/current")).json() == {"shift": None}
    await client.post("/api/v1/shifts", json={"opening_cash_cents": 50000})
    assert (await client.post("/api/v1/shifts", json={"opening_cash_cents": 0})).status_code == 409  # one at a time
    coke = await sku(client, category_id="drink", name="Coca", shelf_price_cents=2500, quantity=10)
    box = await sku(client, category_id="sealed", name="Box", shelf_price_cents=200000, quantity=2)
    await sell(client, [{"sku_id": coke["id"], "quantity": 2}], [pay(5000, tendered_cents=10000)])  # change doesn't count
    await sell(client, [{"sku_id": box["id"]}], [pay(100000), pay(100000, "card")])
    voided = await sell(client, [{"sku_id": coke["id"]}], [pay(2500)])
    await client.post(f"/api/v1/sales/{voided['id']}/void", json={"reason": "error"})
    await client.post("/api/v1/shifts/current/cash-movements", json={"amount_cents": -30000, "reason": "pago a proveedor"})
    await client.post("/api/v1/shifts/current/cash-movements", json={"amount_cents": 1000, "reason": "cambio"})
    big = await client.post("/api/v1/shifts/current/cash-movements", json={"amount_cents": -999999, "reason": "x"})
    assert big.status_code == 409
    cur = (await client.get("/api/v1/shifts/current")).json()["shift"]
    assert cur["expected_cash_cents"] == 50000 + 5000 + 100000 - 30000 + 1000
    closed = (await client.post("/api/v1/shifts/current/close", json={"counted_cash_cents": 125500})).json()
    assert closed["status"] == "closed" and closed["difference_cents"] == -500
    assert closed["by_method_cents"] == {"cash": 105000, "card": 100000} and closed["voided_count"] == 1
    assert closed["sales_count"] == 2 and closed["by_category_cents"] == {"drink": 5000, "sealed": 200000}
    assert (await client.get("/api/v1/shifts/current")).json() == {"shift": None}
    assert (await client.get(f"/api/v1/shifts/{closed['id']}")).json()["expected_cash_cents"] == 126000


async def test_partial_returns_prorate_and_restock(client):
    await client.post("/api/v1/shifts", json={"opening_cash_cents": 50000})
    coke = await sku(client, category_id="drink", name="Coca", shelf_price_cents=1000, quantity=10)
    # 3 cokes with a $1 ticket discount: line total 2900, so units are 966/967/967
    s = await sell(client, [{"sku_id": coke["id"], "quantity": 3}], [pay(2900)], ticket_discount_cents=100)
    line = s["lines"][0]["id"]
    r1 = (await client.post(f"/api/v1/sales/{s['id']}/returns",
                            json={"lines": [{"sale_line_id": line, "quantity": 1}], "refund_method": "cash"})).json()
    r2 = (await client.post(f"/api/v1/sales/{s['id']}/returns",
                            json={"lines": [{"sale_line_id": line, "quantity": 2, "restock": False}], "refund_method": "card"})).json()
    assert r1["refund_cents"] == 966 and r2["refund_cents"] == 2900 - 966
    assert r1["lines"][0]["net_cents"] + r2["lines"][0]["net_cents"] == s["lines"][0]["net_cents"]
    again = await client.post(f"/api/v1/sales/{s['id']}/returns",
                              json={"lines": [{"sale_line_id": line, "quantity": 1}], "refund_method": "cash"})
    assert again.status_code == 409   # nothing left to return
    assert (await client.get(f"/api/v1/skus/{coke['id']}")).json()["quantity"] == 8  # 1 restocked, 2 damaged
    detail = (await client.get(f"/api/v1/sales/{s['id']}")).json()
    assert detail["lines"][0]["returned_quantity"] == 3 and len(detail["returns"]) == 2
    # returned sales can't be voided; daily report nets refunds
    assert (await client.post(f"/api/v1/sales/{s['id']}/void")).status_code == 409
    rep = (await client.get("/api/v1/sales/reports/daily")).json()
    assert rep["returns_count"] == 2 and rep["net_total_cents"] == 0
    shift = (await client.get("/api/v1/shifts/current")).json()["shift"]
    assert shift["expected_cash_cents"] == 50000 + 2900 - 966


async def test_return_window_and_owner_override(client, anon, db):
    from app.services import accounts
    await client.post("/api/v1/shifts", json={"opening_cash_cents": 0})
    coke = await sku(client, category_id="drink", name="Coca", shelf_price_cents=1000, quantity=5)
    s = await sell(client, [{"sku_id": coke["id"]}], [pay(1000, "card")])
    await db.execute(update(Sale).where(Sale.id == s["id"]).values(created_at=datetime.utcnow() - timedelta(days=40)))
    await db.commit()
    await accounts.create_staff(db, "Emp", "emp@s7.mx", "employee", password="clave-larga-123")
    await db.commit()
    emp = (await anon.post("/api/v1/public/auth/login", json={"email": "emp@s7.mx", "password": "clave-larga-123"})).json()["token"]
    body = {"lines": [{"sale_line_id": s["lines"][0]["id"], "quantity": 1}], "refund_method": "card"}
    r = await anon.post(f"/api/v1/sales/{s['id']}/returns", json=body, headers={"Authorization": f"Bearer {emp}"})
    assert r.status_code == 409 and "dueño" in r.json()["detail"]
    assert (await client.post(f"/api/v1/sales/{s['id']}/returns", json=body)).status_code == 201


async def test_employee_voids_only_current_shift(client, anon, db):
    from app.services import accounts
    await accounts.create_staff(db, "Emp", "emp@s7.mx", "employee", password="clave-larga-123")
    await db.commit()
    emp = {"Authorization": "Bearer " + (await anon.post("/api/v1/public/auth/login",
                                                         json={"email": "emp@s7.mx", "password": "clave-larga-123"})).json()["token"]}
    await client.post("/api/v1/shifts", json={"opening_cash_cents": 0})
    coke = await sku(client, category_id="drink", name="Coca", shelf_price_cents=1000, quantity=5)
    old = await sell(client, [{"sku_id": coke["id"]}], [pay(1000)])
    await client.post("/api/v1/shifts/current/close", json={"counted_cash_cents": 1000})
    await client.post("/api/v1/shifts", json={"opening_cash_cents": 0})
    new = await sell(client, [{"sku_id": coke["id"]}], [pay(1000)])
    assert (await anon.post(f"/api/v1/sales/{old['id']}/void", headers=emp)).status_code == 409
    assert (await anon.post(f"/api/v1/sales/{new['id']}/void", headers=emp)).status_code == 200
    assert (await client.post(f"/api/v1/sales/{old['id']}/void")).status_code == 200   # owner can


async def test_cash_refund_needs_shift_and_cash(client):
    coke = await sku(client, category_id="drink", name="Coca", shelf_price_cents=1000, quantity=5)
    s = await sell(client, [{"sku_id": coke["id"]}], [pay(1000, "card")])
    body = {"lines": [{"sale_line_id": s["lines"][0]["id"], "quantity": 1}], "refund_method": "cash"}
    assert (await client.post(f"/api/v1/sales/{s['id']}/returns", json=body)).status_code == 409   # no shift
    await client.post("/api/v1/shifts", json={"opening_cash_cents": 500})
    r = await client.post(f"/api/v1/sales/{s['id']}/returns", json=body)
    assert r.status_code == 409 and "efectivo" in r.json()["detail"]   # only $5 in the drawer
    assert (await client.get(f"/api/v1/skus/{coke['id']}")).json()["quantity"] == 4   # rolled back


async def test_sale_records_staff(client):
    await client.post("/api/v1/shifts", json={"opening_cash_cents": 0})
    coke = await sku(client, category_id="drink", name="Coca", shelf_price_cents=1000, quantity=5)
    s = await sell(client, [{"sku_id": coke["id"]}], [pay(1000)])
    assert s["staff_name"] == "Test Owner"
