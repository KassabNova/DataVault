"""Staff side of online orders (E1 task 10, R12): list, status, pickup, cancel."""
from datetime import date, timedelta


async def _order(anon, client, qty=2, stock=5, price=25000, email="cli@x.mx"):
    sku = (await client.post("/api/v1/skus", json={"category_id": "sealed", "name": "Booster Box",
                                                    "shelf_price_cents": price, "quantity": stock})).json()
    await client.patch(f"/api/v1/skus/{sku['id']}", json={"available_online": True, "online_quantity": stock})
    tok = (await anon.post("/api/v1/public/auth/register",
                           json={"name": "Ana Cliente", "email": email, "password": "clave-larga-123", "accept_terms": True})).json()["token"]
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    order = (await anon.post("/api/v1/public/orders", headers={"Authorization": f"Bearer {tok}"},
                             json={"items": [{"sku_id": sku["id"], "quantity": qty}], "pickup_date": tomorrow})).json()
    return sku, order


async def test_list_open_orders_with_customer_and_search(anon, client):
    sku, order = await _order(anon, client)
    data = (await client.get("/api/v1/orders", params={"status": "open"})).json()
    assert data["total"] == 1 and data["counts"] == {"pending": 1}
    row = data["items"][0]
    assert row["customer"]["name"] == "Ana Cliente" and row["item_count"] == 2
    assert (await client.get("/api/v1/orders", params={"q": "ana"})).json()["total"] == 1
    assert (await client.get("/api/v1/orders", params={"q": f"#{order['id']}"})).json()["total"] == 1
    assert (await client.get("/api/v1/orders", params={"q": "nadie"})).json()["total"] == 0
    detail = (await client.get(f"/api/v1/orders/{order['id']}")).json()
    assert detail["items"][0]["code"] == sku["code"]


async def test_ready_emails_customer_then_pickup_is_a_sale(anon, client, outbox):
    sku, order = await _order(anon, client)
    r = await client.patch(f"/api/v1/orders/{order['id']}/status", params={"status": "ready"})
    assert r.status_code == 200 and r.json()["status"] == "ready"
    msg = outbox.messages()[-1]
    assert msg["To"] == "cli@x.mx" and f"#{order['id']}" in msg["Subject"] and msg["X-Template"] == "order_ready"

    r = await client.post(f"/api/v1/orders/{order['id']}/pickup",
                          json={"payments": [{"method": "card", "amount_cents": 50000}], "expected_total_cents": 50000})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["status"] == "picked_up" and out["payment_status"] == "paid" and out["sale"]["total_cents"] == 50000
    sale = (await client.get(f"/api/v1/sales/{out['sale_id']}")).json()
    assert sale["order_id"] == order["id"] and sale["customer_id"] == order["customer_id"]
    s = (await client.get(f"/api/v1/skus/{sku['id']}")).json()
    assert s["quantity"] == 3 and s["reserved_quantity"] == 0

    again = await client.post(f"/api/v1/orders/{order['id']}/pickup", json={"payments": [{"method": "card", "amount_cents": 50000}]})
    assert again.status_code == 409


async def test_pickup_checks_total_and_cash_needs_shift(anon, client):
    _, order = await _order(anon, client)
    r = await client.post(f"/api/v1/orders/{order['id']}/pickup",
                          json={"payments": [{"method": "card", "amount_cents": 50000}], "expected_total_cents": 49900})
    assert r.status_code == 409
    r = await client.post(f"/api/v1/orders/{order['id']}/pickup", json={"payments": [{"method": "cash", "amount_cents": 50000}]})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "no_open_shift"
    assert (await client.get(f"/api/v1/orders/{order['id']}")).json()["status"] == "pending"


async def test_cancel_releases_reservation_and_emails(anon, client, outbox):
    sku, order = await _order(anon, client)
    assert (await client.get(f"/api/v1/skus/{sku['id']}")).json()["reserved_quantity"] == 2
    r = await client.patch(f"/api/v1/orders/{order['id']}/status", params={"status": "cancelled"})
    assert r.status_code == 200
    s = (await client.get(f"/api/v1/skus/{sku['id']}")).json()
    assert s["reserved_quantity"] == 0 and s["quantity"] == 5 and s["online_quantity"] == 5
    assert outbox.messages()[-1]["X-Template"] == "order_cancelled"
    assert (await client.post(f"/api/v1/orders/{order['id']}/pickup",
                              json={"payments": [{"method": "card", "amount_cents": 50000}]})).status_code == 409


async def test_sales_list_rows_and_shift_list(client):
    from tests.test_shifts_returns import pay, sell, sku
    await client.post("/api/v1/shifts", json={"opening_cash_cents": 10000})
    coke = await sku(client, category_id="drink", name="Coca", shelf_price_cents=2500, quantity=9)
    await sell(client, [{"sku_id": coke["id"], "quantity": 2}], [pay(5000)])
    await sell(client, [{"sku_id": coke["id"]}], [pay(2500, "card")])
    shift = (await client.get("/api/v1/shifts/current")).json()["shift"]
    rows = (await client.get("/api/v1/sales", params={"shift_id": shift["id"]})).json()["items"]
    assert len(rows) == 2 and rows[0]["methods"] == ["card"] and rows[1]["item_count"] == 2
    assert rows[0]["staff_name"] == "Test Owner" and rows[0]["refunded_cents"] == 0
    assert (await client.get("/api/v1/sales", params={"method": "cash"})).json()["total"] == 1
    listed = (await client.get("/api/v1/shifts")).json()[0]
    assert listed["opened_by_name"] == "Test Owner" and listed["sales_count"] == 2 and listed["sales_total_cents"] == 7500
    assert shift["opened_by_name"] == "Test Owner"


def test_store_day_bounds_are_mexico_city():
    from datetime import date, datetime
    from app.store_time import day_bounds_utc
    start, end = day_bounds_utc(date(2026, 12, 28))
    assert start == datetime(2026, 12, 28, 6) and end == datetime(2026, 12, 29, 6)  # CST, UTC−6


async def test_evening_sale_counts_on_store_day(client, db):
    from datetime import datetime
    from sqlalchemy import update
    from app.models.sale import Sale
    from tests.test_shifts_returns import pay, sell, sku
    coke = await sku(client, category_id="drink", name="Coca", shelf_price_cents=2500, quantity=9)
    s = await sell(client, [{"sku_id": coke["id"]}], [pay(2500, "card")])
    await db.execute(update(Sale).where(Sale.id == s["id"]).values(created_at=datetime(2026, 12, 29, 3, 30)))  # 21:30 on the 28th
    await db.commit()
    assert (await client.get("/api/v1/sales", params={"day": "2026-12-28"})).json()["total"] == 1
    assert (await client.get("/api/v1/sales", params={"day": "2026-12-29"})).json()["total"] == 0
    assert (await client.get("/api/v1/sales/reports/daily", params={"day": "2026-12-28"})).json()["sales_count"] == 1
