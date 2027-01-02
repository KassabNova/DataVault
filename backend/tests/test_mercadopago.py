"""E19 task 1: Mercado Pago Orders API client (mocked HTTP) and the payment row."""
import json

import httpx
import pytest

from app.models.customer import Customer
from app.models.order import Order
from app.models.payment import Payment
from app.payments import mercadopago as mp

OXXO_REPLY = {"id": "ORD01TEST", "status": "action_required", "status_detail": "waiting_payment", "live_mode": False,
              "transactions": {"payments": [{"id": "PAY01TEST", "amount": "464.00", "status": "action_required",
                                             "payment_method": {"id": "oxxo", "type": "ticket",
                                                                "ticket_url": "https://mp.test/ticket",
                                                                "barcode_content": "3335008800", "reference": "123"}}]}}


def test_order_body_methods():
    oxxo = mp.order_body(amount_cents=46400, external_reference="S7-9", email="a@b.mx", method="oxxo", pending_days=3)
    assert oxxo["processing_mode"] == "automatic" and oxxo["total_amount"] == "464.00"
    assert "expiration_time" not in oxxo               # not allowed at order level in automatic mode
    pay = oxxo["transactions"]["payments"][0]
    assert pay == {"amount": "464.00", "expiration_time": "P3D", "payment_method": {"id": "oxxo", "type": "ticket"}}
    spei = mp.order_body(amount_cents=100, external_reference="x", email="a@b.mx", method="spei")
    assert spei["transactions"]["payments"][0]["payment_method"] == {"id": "clabe", "type": "bank_transfer"}
    card = mp.order_body(amount_cents=100, external_reference="x", email="a@b.mx", method="card",
                         card={"token": "tok", "payment_method_id": "master"})
    assert card["transactions"]["payments"][0]["payment_method"] == {"id": "master", "type": "credit_card", "token": "tok",
                                                                      "installments": 1}
    with pytest.raises(ValueError):
        mp.order_body(amount_cents=100, external_reference="x", email="a@b.mx", method="card", card={"token": "t"})
    with pytest.raises(ValueError):
        mp.order_body(amount_cents=100, external_reference="x", email="a@b.mx", method="bitcoin")


async def test_retry_on_429_keeps_idempotency_key():
    seen = []

    def handler(req: httpx.Request):
        seen.append((req.headers.get("X-Idempotency-Key"), req.headers["Authorization"]))
        if len(seen) == 1:
            return httpx.Response(429, headers={"Retry-After": "1"})
        return httpx.Response(201, json=OXXO_REPLY)

    waits = []

    async def sleep(s):
        waits.append(s)

    c = mp.Client(token="TEST-abc", transport=httpx.MockTransport(handler), sleep=sleep)
    out = await c.create_order({"x": 1}, "key-1")
    assert out["id"] == "ORD01TEST" and waits == [1.0]
    assert seen == [("key-1", "Bearer TEST-abc")] * 2


async def test_start_payment_stores_row(db):
    cu = Customer(email="pay@test.mx", name="Pago")
    db.add(cu)
    await db.flush()
    order = Order(customer_id=cu.id, subtotal_cents=46400, total_cents=46400, pickup_date="2027-01-05")
    db.add(order)
    await db.flush()
    bodies = []

    def ok(req):
        bodies.append(json.loads(req.content))
        return httpx.Response(201, json=OXXO_REPLY)

    p = await mp.start_payment(db, order, "oxxo", cu.email, client=mp.Client(token="TEST-x", transport=httpx.MockTransport(ok)))
    await db.commit()
    assert bodies[0]["external_reference"] == f"S7-{order.id}" and bodies[0]["payer"]["email"] == "pay@test.mx"
    row = await db.get(Payment, p.id)
    assert (row.mp_order_id, row.mp_payment_id, row.status, row.status_detail) == ("ORD01TEST", "PAY01TEST", "action_required", "waiting_payment")
    assert row.ticket_url == "https://mp.test/ticket" and row.reference == "3335008800" and row.expires_at and row.live_mode is False

    bad = await mp.start_payment(db, order, "spei", cu.email, client=mp.Client(
        token="TEST-x", transport=httpx.MockTransport(lambda r: httpx.Response(400, json={"errors": [{"code": "invalid"}]}))))
    assert bad.status == "error" and "invalid" in bad.error and bad.idempotency_key != row.idempotency_key


async def test_no_token():
    with pytest.raises(mp.MPError):
        await mp.Client(token="").get_order("ORD1")
