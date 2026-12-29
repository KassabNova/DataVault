"""E2 task 4: customers on tickets — earn, store credit, redemption, voids, returns."""
import pytest

from app.services import ledger
from tests.test_shifts_returns import pay, sku


@pytest.fixture
async def shop(client):
    await client.post("/api/v1/shifts", json={"opening_cash_cents": 100000})
    box = await sku(client, category_id="sealed", name="Box", shelf_price_cents=220000, quantity=5)
    coke = await sku(client, category_id="drink", name="Coca", shelf_price_cents=2500, quantity=20)
    m = (await client.post("/api/v1/customers", json={"name": "Mariana", "email": "m@x.mx", "phone": "3311112222"})).json()
    return box, coke, m


async def _sale(client, body):
    r = await client.post("/api/v1/sales", json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def _cust(client, cid):
    return (await client.get(f"/api/v1/customers/{cid}")).json()


async def test_worked_example_end_to_end(client, db, shop):
    """design.md: box + coke, redeem 100 points, $1,000 credit, $1,125 cash → 45.38 points."""
    box, coke, m = shop
    await client.post(f"/api/v1/customers/{m['id']}/credit-adjustments", json={"delta_cents": 100000, "note": "saldo"})
    await client.post(f"/api/v1/customers/{m['id']}/points-adjustments", json={"delta_cents": 10000, "note": "saldo"})
    s = await _sale(client, {"customer_id": m["id"], "points_redeem_cents": 10000,
                             "lines": [{"sku_id": box["id"]}, {"sku_id": coke["id"]}],
                             "payments": [pay(100000, "store_credit"), pay(112500, tendered_cents=120000)],
                             "expected_total_cents": 212500})
    assert s["total_cents"] == 212500 and s["discount_cents"] == 10000 and s["points_redeemed_cents"] == 10000
    assert s["points_earned_cents"] == 4538 and s["customer"]["name"] == "Mariana"
    c = await _cust(client, m["id"])
    assert c["credit_cents"] == 0 and c["points_cents"] == 4538
    assert sum(l["tax_cents"] for l in s["lines"]) == s["tax_cents"] and s["tax_cents"] < 30690  # tax on the reduced total
    await ledger.check_balances(db, m["id"])


async def test_guards(client, shop):
    box, coke, m = shop
    r = await client.post("/api/v1/sales", json={"lines": [{"sku_id": coke["id"]}], "payments": [pay(2500, "store_credit")]})
    assert r.status_code == 422 and "cliente" in r.json()["detail"]
    r = await client.post("/api/v1/sales", json={"customer_id": m["id"], "lines": [{"sku_id": coke["id"]}], "payments": [pay(2500, "store_credit")]})
    assert r.status_code == 422 and "crédito" in r.json()["detail"]
    r = await client.post("/api/v1/sales", json={"customer_id": m["id"], "points_redeem_cents": 5000,
                                                 "lines": [{"sku_id": box["id"]}], "payments": [pay(215000, "card")]})
    assert r.status_code == 422 and "máximo" in r.json()["detail"]
    walk_in = await _sale(client, {"lines": [{"sku_id": coke["id"]}], "payments": [pay(2500, "card")]})
    assert walk_in["points_earned_cents"] == 0


async def test_big_redemption_needs_emailed_code(client, shop, outbox):
    box, _, m = shop
    await client.post(f"/api/v1/customers/{m['id']}/points-adjustments", json={"delta_cents": 100000, "note": "saldo"})
    body = {"customer_id": m["id"], "points_redeem_cents": 60000, "lines": [{"sku_id": box["id"]}], "payments": [pay(160000, "card")]}
    assert "código" in (await client.post("/api/v1/sales", json=body)).json()["detail"]
    assert (await client.post(f"/api/v1/customers/{m['id']}/redeem-code")).json()["sent_to"] == "m@x.mx"
    msg = outbox.messages()[-1]
    code = msg["Subject"].split(": ")[1].split(" ")[0]
    assert (await client.post("/api/v1/sales", json={**body, "redeem_code": "000000" if code != "000000" else "111111"})).status_code == 422
    await client.post(f"/api/v1/customers/{m['id']}/redeem-code")
    code = outbox.messages()[-1]["Subject"].split(": ")[1].split(" ")[0]
    assert (await client.post("/api/v1/sales", json={**body, "redeem_code": code})).status_code == 201


async def test_void_reverses_everything(client, db, shop):
    box, coke, m = shop
    await client.post(f"/api/v1/customers/{m['id']}/credit-adjustments", json={"delta_cents": 5000, "note": "saldo"})
    s = await _sale(client, {"customer_id": m["id"], "lines": [{"sku_id": coke["id"], "quantity": 4}],
                             "payments": [pay(5000, "store_credit"), pay(5000)]})
    assert s["points_earned_cents"] > 0
    await client.post(f"/api/v1/sales/{s['id']}/void", json={"reason": "error"})
    c = await _cust(client, m["id"])
    assert (c["credit_cents"], c["points_cents"]) == (5000, 0)
    await ledger.check_balances(db, m["id"])


async def test_partial_return_proportional_and_to_store_credit(client, db, shop):
    box, coke, m = shop
    await client.post(f"/api/v1/customers/{m['id']}/points-adjustments", json={"delta_cents": 5000, "note": "saldo"})
    s = await _sale(client, {"customer_id": m["id"], "points_redeem_cents": 5000,
                             "lines": [{"sku_id": box["id"]}, {"sku_id": coke["id"], "quantity": 2}],
                             "payments": [pay(220000, "card")]})
    box_line = next(l for l in s["lines"] if l["sku_id"] == box["id"])
    earned_before = (await _cust(client, m["id"]))["points_cents"]
    r = await client.post(f"/api/v1/sales/{s['id']}/returns", json={"lines": [{"sale_line_id": box_line["id"], "quantity": 1}],
                                                                    "refund_method": "store_credit"})
    assert r.status_code == 201, r.text
    c = await _cust(client, m["id"])
    assert c["credit_cents"] == r.json()["refund_cents"] == box_line["total_cents"]
    led = (await client.get(f"/api/v1/customers/{m['id']}/ledger")).json()
    ret = [e for e in led if e["ref_type"] == "sale_return"]
    taken = -sum(e["delta_cents"] for e in ret if e["account"] == "points" and e["delta_cents"] < 0)
    back = sum(e["delta_cents"] for e in ret if e["account"] == "points" and e["delta_cents"] > 0)
    assert 0 < taken < s["points_earned_cents"] and 0 < back < 5000
    assert c["points_cents"] == earned_before - taken + back
    await ledger.check_balances(db, m["id"])
    walk = await _sale(client, {"lines": [{"sku_id": coke["id"]}], "payments": [pay(2500, "card")]})
    r = await client.post(f"/api/v1/sales/{walk['id']}/returns", json={"lines": [{"sale_line_id": walk["lines"][0]["id"], "quantity": 1}],
                                                                       "refund_method": "store_credit"})
    assert r.status_code == 409


async def test_rules_endpoint(client):
    r = (await client.get("/api/v1/loyalty/rules")).json()
    assert r["rates_bp"]["sealed"] == 200 and r["cash_bonus_bp"] == 200 and r["redeem_step"] == 50
