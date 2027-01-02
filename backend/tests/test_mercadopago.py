"""E19 task 1: Mercado Pago Checkout Pro on the Orders API (mocked HTTP) and the payment row."""
import json

import httpx
import pytest

from app.models.customer import Customer
from app.models.order import Order
from app.models.payment import Payment
from app.models.sku import OrderLine
from app.payments import mercadopago as mp
from app.settings_registry import set_setting

CREATED = {"id": "ORDTST01X", "type": "online", "processing_mode": "manual", "status": "created", "status_detail": "created",
           "checkout_url": "https://www.mercadopago.com.mx/checkout/v1/redirect?order_id=ORDTST01X"}
PAID = {**CREATED, "status": "processed", "status_detail": "accredited", "transactions": {"payments": [
    {"id": "PAY01X", "status": "processed", "payment_method": {"id": "master", "type": "credit_card", "installments": 1}}]}}


def test_order_body():
    b = mp.order_body(amount_cents=46400, external_reference="S7-9", email="a@b.mx", max_installments=3, pending_days=3,
                      items=[{"title": "Booster", "quantity": 2, "unit_price_cents": 23200}], return_url="https://s7.mx/mis-pedidos/9")
    assert b["processing_mode"] == "manual" and b["total_amount"] == "464.00" and b["expiration_time"] == "P3D"
    assert b["items"] == [{"title": "Booster", "quantity": 2, "unit_price": "232.00"}]
    assert b["config"]["payment_method"] == {"max_installments": 3}
    assert b["config"]["default_payment_due_date"] == "P3D"
    assert b["config"]["online"]["success_url"] == "https://s7.mx/mis-pedidos/9" and b["config"]["online"]["auto_return"] == "all"
    # items that don't add up (a discount) are left out; OXXO can be turned off
    b = mp.order_body(amount_cents=40000, external_reference="x", email="a@b.mx", allow_cash=False,
                      items=[{"title": "Booster", "quantity": 2, "unit_price_cents": 23200}])
    assert "items" not in b and b["config"]["payment_method"]["not_allowed_types"] == ["ticket", "atm"]
    b2 = mp.order_body(amount_cents=100, external_reference="x", email="a@b.mx", allow_cash=False, allow_spei=False)
    assert b2["config"]["payment_method"]["not_allowed_types"] == ["ticket", "atm", "bank_transfer"]
    assert "not_allowed_types" not in mp.order_body(amount_cents=100, external_reference="x", email="a@b.mx")["config"]["payment_method"]
    assert "online" not in b["config"]


async def test_retry_on_429_keeps_idempotency_key():
    seen, waits = [], []

    def handler(req: httpx.Request):
        seen.append((req.headers.get("X-Idempotency-Key"), req.headers["Authorization"]))
        return httpx.Response(429, headers={"Retry-After": "1"}) if len(seen) == 1 else httpx.Response(201, json=CREATED)

    async def sleep(s):
        waits.append(s)

    c = mp.Client(token="APP_USR-abc", transport=httpx.MockTransport(handler), sleep=sleep)
    assert (await c.create_order({"x": 1}, "key-1"))["id"] == "ORDTST01X" and waits == [1.0]
    assert seen == [("key-1", "Bearer APP_USR-abc")] * 2


async def test_start_payment_and_apply(db):
    cu = Customer(email="pay@test.mx", name="Pago")
    db.add(cu)
    await db.flush()
    order = Order(customer_id=cu.id, subtotal_cents=46400, total_cents=46400, pickup_date="2027-01-05")
    db.add(order)
    await db.flush()
    from app.models.sku import Sku
    s = Sku(category_id="sealed", name="Booster", shelf_price_cents=23200, quantity=5, code="SE-RB-999999")
    db.add(s)
    await db.flush()
    db.add(OrderLine(order_id=order.id, sku_id=s.id, description="Booster", quantity=2, unit_price_cents=23200))
    await set_setting(db, "mp_max_installments", 3)
    await db.flush()
    bodies = []

    def ok(req):
        bodies.append(json.loads(req.content))
        return httpx.Response(201, json=CREATED)

    p = await mp.start_payment(db, order, cu.email, client=mp.Client(token="APP_USR-x", transport=httpx.MockTransport(ok)))
    await db.commit()
    b = bodies[0]
    assert b["external_reference"] == f"S7-{order.id}" and b["payer"]["email"] == "pay@test.mx"
    assert b["items"][0]["quantity"] == 2 and b["config"]["payment_method"]["max_installments"] == 3
    assert b["config"]["online"]["success_url"].endswith(f"/mis-pedidos/{order.id}")
    assert b["config"]["payment_method"]["not_allowed_types"] == ["ticket", "atm", "bank_transfer"]   # defaults: cards only
    row = await db.get(Payment, p.id)
    assert (row.mp_order_id, row.status, row.method) == ("ORDTST01X", "created", "checkout_pro")
    assert row.checkout_url.startswith("https://www.mercadopago.com.mx/") and row.expires_at

    mp.apply(row, PAID)
    assert (row.status, row.status_detail, row.mp_payment_id, row.method) == ("processed", "accredited", "PAY01X", "credit_card")

    bad = await mp.start_payment(db, order, cu.email, client=mp.Client(
        token="APP_USR-x", transport=httpx.MockTransport(lambda r: httpx.Response(400, json={"errors": [{"code": "invalid"}]}))))
    assert bad.status == "error" and "invalid" in bad.error and bad.idempotency_key != row.idempotency_key


async def test_test_account_check_and_no_token():
    me = httpx.MockTransport(lambda r: httpx.Response(200, json={"id": 1, "tags": ["test_user", "normal"]}))
    assert await mp.Client(token="APP_USR-x", transport=me).is_test_account()
    with pytest.raises(mp.MPError):
        await mp.Client(token="").get_order("ORD1")
