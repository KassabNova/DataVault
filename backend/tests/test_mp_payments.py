"""E19 tasks 2–3: pay online with Checkout Pro, the signed webhook (replayed events), refresh, reconcile and expiry.

Mercado Pago is replaced by an in-memory fake behind httpx.MockTransport; events are signed the way MP signs them.
"""
import json
from datetime import datetime, timedelta

import httpx
import pytest

from app.config import settings
from app.models.payment import Payment, PaymentEvent
from app.payments import mercadopago as mp
from app.payments import service as pay_svc
from app.store_time import today

SECRET = "test-webhook-secret"


class FakeMP:
    """POST /v1/orders creates; GET returns the current state; tests move the state with `pay(...)`."""

    def __init__(self):
        self.orders: dict[str, dict] = {}
        self.calls: list[tuple[str, str]] = []
        self.refunds: list[tuple[str, dict]] = []

    def handler(self, req: httpx.Request):
        self.calls.append((req.method, req.url.path))
        if req.method == "POST" and req.url.path == "/v1/orders":
            body = json.loads(req.content)
            oid = f"ORDTST{len(self.orders) + 1:04d}"
            self.orders[oid] = {"id": oid, "status": "created", "status_detail": "created", "external_reference": body["external_reference"],
                                "total_amount": body["total_amount"], "checkout_url": f"https://www.mercadopago.com.mx/checkout/v1/redirect?order_id={oid}"}
            return httpx.Response(201, json=self.orders[oid])
        if req.method == "GET" and req.url.path.startswith("/v1/payments/"):
            return httpx.Response(200, json={"id": req.url.path.rsplit("/", 1)[1], "transaction_amount": 464,
                                             "fee_details": [{"amount": 19.77, "fee_payer": "collector", "type": "mercadopago_fee"}]})
        if req.method == "POST" and req.url.path.endswith("/refund"):
            oid = req.url.path.split("/")[3]
            body = json.loads(req.content or b"{}")
            self.refunds.append((oid, body))
            o = self.orders[oid]
            if not body:
                o.update(status="refunded", status_detail="refunded")
            return httpx.Response(201, json=o)
        if req.method == "POST" and req.url.path.endswith("/cancel"):
            oid = req.url.path.split("/")[3]
            o = self.orders[oid]
            if o["status"] not in ("created", "action_required"):
                return httpx.Response(409, json={"message": "cannot cancel"})
            o.update(status="canceled", status_detail="canceled")
            return httpx.Response(200, json=o)
        if req.method == "GET" and req.url.path.startswith("/v1/orders/"):
            o = self.orders.get(req.url.path.rsplit("/", 1)[1])
            return httpx.Response(200, json=o) if o else httpx.Response(404, json={"message": "not found"})
        return httpx.Response(404)

    def pay(self, oid: str, status: str, detail: str, ptype: str = "credit_card", **pm):
        o = self.orders[oid]
        o.update(status=status, status_detail=detail)
        o["transactions"] = {"payments": [{"id": f"PAY{oid[6:]}", "reference_id": f"9{oid[6:]}", "status": status, "status_detail": detail,
                                           "payment_method": {"id": "master" if ptype == "credit_card" else "oxxo", "type": ptype, **pm}}]}
        o.pop("checkout_url", None)


@pytest.fixture
def fake(monkeypatch):
    f = FakeMP()
    monkeypatch.setattr(settings, "mp_access_token", "APP_USR-test")
    monkeypatch.setattr(settings, "mp_webhook_secret", SECRET)
    real = mp.Client.__init__

    def init(self, token=None, base=None, transport=None, retries=3, sleep=None):
        async def nosleep(_):
            return None
        real(self, token, base, transport or httpx.MockTransport(f.handler), retries, sleep or nosleep)

    monkeypatch.setattr(mp.Client, "__init__", init)
    return f


async def _setup(anon, client, stock=5, price=23200):
    sku = (await client.post("/api/v1/skus", json={"category_id": "sealed", "name": "Booster Box", "shelf_price_cents": price,
                                                    "quantity": stock})).json()
    await client.patch(f"/api/v1/skus/{sku['id']}", json={"available_online": True, "online_quantity": stock})
    tok = (await anon.post("/api/v1/public/auth/register", json={"name": "Ana", "email": "ana@x.mx", "password": "clave-larga-123",
                                                                "accept_terms": True})).json()["token"]
    return sku, {"Authorization": f"Bearer {tok}"}


async def _place(anon, sku, me, pay_online=True, qty=2):
    r = await anon.post("/api/v1/public/orders", headers=me, json={
        "items": [{"sku_id": sku["id"], "quantity": qty}], "pickup_date": (today() + timedelta(days=1)).isoformat(),
        "pay_online": pay_online})
    assert r.status_code == 201, r.text
    return r.json()


def _signed(data_id: str, request_id="req-1", ts="1767330000", secret=SECRET):
    return {"x-signature": mp.sign(secret, data_id, request_id, ts), "x-request-id": request_id, "content-type": "application/json"}


async def _hook(anon, data_id, headers=None):
    body = {"action": "order.processed", "type": "order", "data": {"id": data_id}, "live_mode": False}
    return await anon.post(f"/api/v1/public/payments/mp/webhook?data.id={data_id}&type=order",
                           content=json.dumps(body), headers=headers if headers is not None else _signed(data_id))


def test_signature_matches_sdk_manifest():
    # same manifest as mercadopago 3.7.0 webhook/validator.py
    assert mp.signature_manifest("ORD1", "rid", "123") == "id:ORD1;request-id:rid;ts:123;"
    assert mp.signature_manifest(None, None, "123") == "ts:123;"
    h = mp.sign("s", "ORD1", "rid", "123")
    assert mp.verify_signature(h, "rid", "ORD1", "s")
    assert not mp.verify_signature(h, "rid", "ORD2", "s") and not mp.verify_signature(h, "other", "ORD1", "s")
    assert not mp.verify_signature(h, "rid", "ORD1", "") and not mp.verify_signature("garbage", "rid", "ORD1", "s")
    assert not mp.verify_signature(h.replace("v1=", "v2="), "rid", "ORD1", "s")


async def test_pay_online_card_approved_by_webhook(anon, client, fake, outbox, db):
    sku, me = await _setup(anon, client)
    assert (await anon.get("/api/v1/public/payments/options")).json()["mercadopago"] is True
    order = await _place(anon, sku, me)
    assert order["payment_method"] == "mercadopago" and order["payment"]["status"] == "created"
    oid = order["payment"]["checkout_url"].split("order_id=")[1]
    # still held like any order
    s = (await client.get(f"/api/v1/skus/{sku['id']}")).json()
    assert s["reserved_quantity"] == 2

    fake.pay(oid, "processed", "accredited")
    r = await _hook(anon, oid)
    assert r.status_code == 200
    got = (await anon.get(f"/api/v1/public/orders/{order['id']}", headers=me)).json()
    assert got["payment_status"] == "paid" and got["payment"]["status"] == "processed" and got["payment"]["method"] == "credit_card"
    assert got["payment"]["checkout_url"] is None
    assert any(m["X-Template"] == "order_paid" for m in outbox.messages())
    ev = (await db.execute(__import__("sqlalchemy").select(PaymentEvent))).scalars().all()
    assert len(ev) == 1 and ev[0].signature_ok and ev[0].result == "changed"
    p = (await db.execute(__import__("sqlalchemy").select(Payment))).scalars().first()
    await db.refresh(p)
    assert p.fee_cents == 1977                                         # MP's fee, from GET /v1/payments/{number}
    rep = (await client.get("/api/v1/admin/reports/sales")).json()["mercadopago"]
    assert rep["payments"] == 1 and rep["fee_cents"] == 1977 and rep["paid_cents"] == order["total_cents"]

    # a replay of the same event is harmless; the paid email is not sent twice
    before = len(outbox.messages())
    assert (await _hook(anon, oid, _signed(oid, "req-2"))).status_code == 200
    assert len(outbox.messages()) == before
    # «listo» email says it is already paid
    await client.patch(f"/api/v1/orders/{order['id']}/status", params={"status": "ready"})
    ready = outbox.messages()[-1]
    assert ready["X-Template"] == "order_ready" and "Ya está pagado" in ready.get_body(("plain",)).get_content()
    # a paid order can't be paid again
    assert (await anon.post(f"/api/v1/public/orders/{order['id']}/pay", headers=me)).status_code == 409


async def test_bad_or_missing_signature_is_rejected_and_logged(anon, client, fake, monkeypatch, db):
    sku, me = await _setup(anon, client)
    order = await _place(anon, sku, me)
    oid = order["payment"]["checkout_url"].split("order_id=")[1]
    fake.pay(oid, "processed", "accredited")
    assert (await _hook(anon, oid, _signed(oid, secret="wrong"))).status_code == 401
    assert (await _hook(anon, oid, {"content-type": "application/json"})).status_code == 401
    monkeypatch.setattr(settings, "mp_webhook_secret", "")           # no secret configured: fail closed
    assert (await _hook(anon, oid, _signed(oid))).status_code == 401
    got = (await anon.get(f"/api/v1/public/orders/{order['id']}", headers=me)).json()
    assert got["payment_status"] == "pending"                           # nothing was trusted
    evs = (await db.execute(__import__("sqlalchemy").select(PaymentEvent))).scalars().all()
    assert len(evs) == 3 and not any(e.signature_ok for e in evs) and all(e.processed_at is None for e in evs)


async def test_rejected_card_then_retry_and_refresh(anon, client, fake):
    sku, me = await _setup(anon, client)
    order = await _place(anon, sku, me)
    first = order["payment"]["checkout_url"].split("order_id=")[1]
    fake.pay(first, "failed", "cc_rejected_other_reason")
    # no webhook: the order page's refresh asks MP itself
    got = (await anon.post(f"/api/v1/public/orders/{order['id']}/payment/refresh", headers=me)).json()
    assert got["payment_status"] == "pending" or got["payment"]["status"] == "created"   # refreshed < 5 s after creation
    async with __import__("app.database", fromlist=["x"]).async_session() as s:
        p = (await s.execute(__import__("sqlalchemy").select(Payment))).scalars().first()
        p.updated_at = datetime.utcnow() - timedelta(seconds=10)
        await s.commit()
    got = (await anon.post(f"/api/v1/public/orders/{order['id']}/payment/refresh", headers=me)).json()
    assert got["payment_status"] == "failed" and got["payment"]["status_detail"] == "cc_rejected_other_reason"
    assert got["status"] == "pending"                                    # still held: they can try again
    again = (await anon.post(f"/api/v1/public/orders/{order['id']}/pay", headers=me)).json()
    assert again["payment_status"] == "pending"         # a fresh attempt clears the old decline
    second = again["payment"]["checkout_url"].split("order_id=")[1]
    assert second != first
    fake.pay(second, "processed", "accredited")
    await _hook(anon, second)
    assert (await anon.get(f"/api/v1/public/orders/{order['id']}", headers=me)).json()["payment_status"] == "paid"
    # a late failure of the old attempt doesn't un-pay the order
    await _hook(anon, first, _signed(first, "req-9"))
    assert (await anon.get(f"/api/v1/public/orders/{order['id']}", headers=me)).json()["payment_status"] == "paid"


async def test_oxxo_pending_then_expires_and_releases_stock(anon, client, fake, db, outbox):
    sku, me = await _setup(anon, client)
    order = await _place(anon, sku, me)
    oid = order["payment"]["checkout_url"].split("order_id=")[1]
    fake.pay(oid, "action_required", "waiting_payment", "ticket", ticket_url="https://mp.test/ticket", barcode_content="3335")
    await _hook(anon, oid)
    got = (await anon.get(f"/api/v1/public/orders/{order['id']}", headers=me)).json()
    assert got["payment_status"] == "awaiting" and got["payment"]["ticket_url"] == "https://mp.test/ticket"
    assert got["payment"]["reference"] == "3335"
    assert (await anon.post(f"/api/v1/public/orders/{order['id']}/pay", headers=me)).status_code == 409   # pending OXXO
    # before the due date nothing happens; after it, still unpaid → cancelled, stock back
    out = await pay_svc.reconcile(db, now=datetime.utcnow() + timedelta(days=1), min_age_s=0)
    await db.commit()
    assert out["expired"] == 0 and out["checked"] == 1
    out = await pay_svc.reconcile(db, now=datetime.utcnow() + timedelta(days=4), min_age_s=0)
    await db.commit()
    assert out["expired"] == 1
    got = (await anon.get(f"/api/v1/public/orders/{order['id']}", headers=me)).json()
    assert got["status"] == "cancelled"
    s = (await client.get(f"/api/v1/skus/{sku['id']}")).json()
    assert s["reserved_quantity"] == 0 and s["online_quantity"] == 5
    assert outbox.messages()[-1]["X-Template"] == "order_cancelled"


async def test_reconcile_catches_missed_webhook_and_pay_at_pickup_is_untouched(anon, client, fake, db):
    sku, me = await _setup(anon, client, stock=10)
    online = await _place(anon, sku, me)
    offline = await _place(anon, sku, me, pay_online=False)
    assert offline["payment"] is None and offline["payment_method"] is None
    oid = online["payment"]["checkout_url"].split("order_id=")[1]
    fake.pay(oid, "processed", "accredited")
    out = await pay_svc.reconcile(db, now=datetime.utcnow() + timedelta(days=10), min_age_s=0)
    await db.commit()
    assert out == {"checked": 1, "changed": 1, "expired": 0, "errors": 0}
    assert (await anon.get(f"/api/v1/public/orders/{online['id']}", headers=me)).json()["payment_status"] == "paid"
    assert (await anon.get(f"/api/v1/public/orders/{offline['id']}", headers=me)).json()["status"] == "pending"


async def test_mp_down_keeps_the_order(anon, client, fake, monkeypatch):
    sku, me = await _setup(anon, client)

    def down(req):
        return httpx.Response(503)

    monkeypatch.setattr(fake, "handler", down)
    order = await _place(anon, sku, me)
    assert order["status"] == "pending" and order["payment"]["status"] == "error" and order["payment"]["error"] is True


async def test_pay_online_unavailable_without_token(anon, client, monkeypatch):
    monkeypatch.setattr(settings, "mp_access_token", "")
    sku, me = await _setup(anon, client)
    r = await anon.post("/api/v1/public/orders", headers=me, json={
        "items": [{"sku_id": sku["id"], "quantity": 1}], "pickup_date": (today() + timedelta(days=1)).isoformat(), "pay_online": True})
    assert r.status_code == 400
    assert (await anon.get("/api/v1/public/payments/options")).json()["mercadopago"] is False


async def test_declined_card_in_binary_mode_waits_for_retry(anon, client, fake):
    sku, me = await _setup(anon, client)
    order = await _place(anon, sku, me)
    oid = order["payment"]["checkout_url"].split("order_id=")[1]
    # binary mode (default): MP rejects the card and keeps the order open for another attempt on its page
    o = fake.orders[oid]
    o.update(status="action_required", status_detail="waiting_retry")
    o["transactions"] = {"payments": [
        {"id": "PAY1", "attempt_number": 1, "status": "failed", "status_detail": "rejected_by_issuer", "payment_method": {"type": "credit_card"}}]}
    await _hook(anon, oid)
    got = (await anon.get(f"/api/v1/public/orders/{order['id']}", headers=me)).json()
    assert got["payment_status"] == "failed" and got["payment"]["decline"] == "rejected_by_issuer"
    assert got["payment"]["checkout_url"]                  # the same MP page still takes a retry
    assert (await anon.post(f"/api/v1/public/orders/{order['id']}/pay", headers=me)).status_code == 200
    # second attempt on the first MP order succeeds: the last attempt wins
    o.update(status="processed", status_detail="accredited")
    o["transactions"]["payments"].append({"id": "PAY2", "attempt_number": 2, "status": "processed", "status_detail": "accredited",
                                          "payment_method": {"type": "debit_card"}})
    await _hook(anon, oid, _signed(oid, "req-3"))
    got = (await anon.get(f"/api/v1/public/orders/{order['id']}", headers=me)).json()
    assert got["payment_status"] == "paid"


def test_binary_body_and_last_attempt():
    assert mp.order_body(amount_cents=100, external_reference="x", email="a@b.mx", binary=True)["capture_mode"] == "automatic"
    assert "capture_mode" not in mp.order_body(amount_cents=100, external_reference="x", email="a@b.mx")
    s = mp.summary({"id": "O", "status": "processed", "transactions": {"payments": [
        {"id": "P2", "attempt_number": 2, "status": "processed"}, {"id": "P1", "attempt_number": 1, "status": "failed"}]}})
    assert s["mp_payment_id"] == "P2" and s["payment_status"] == "processed"


async def test_paid_online_order_is_delivered_without_charging(anon, client, fake):
    sku, me = await _setup(anon, client)
    order = await _place(anon, sku, me)
    oid = order["payment"]["checkout_url"].split("order_id=")[1]
    fake.pay(oid, "processed", "accredited")
    await _hook(anon, oid)
    # staff can't cancel it (refund first) and the POS can't use the online method
    assert (await client.patch(f"/api/v1/orders/{order['id']}/status", params={"status": "cancelled"})).status_code == 409
    no_shift_needed = await client.post(f"/api/v1/orders/{order['id']}/pickup", json={"payments": [], "expected_total_cents": order["total_cents"]})
    assert no_shift_needed.status_code == 200, no_shift_needed.text
    out = no_shift_needed.json()
    assert out["status"] == "picked_up" and out["payment_method"] == "mercadopago"
    sale = (await client.get(f"/api/v1/sales/{out['sale_id']}")).json()
    assert [(p["method"], p["amount_cents"], p["reference"]) for p in sale["payments"]] == [("mercadopago", order["total_cents"], f"PAY{oid[6:]}")]
    s = (await client.get(f"/api/v1/skus/{sku['id']}")).json()
    assert s["quantity"] == 3 and s["reserved_quantity"] == 0


async def test_pos_cannot_take_mercadopago_and_unpaid_needs_payment(anon, client, fake):
    sku, me = await _setup(anon, client)
    r = await client.post("/api/v1/sales", json={"lines": [{"sku_id": sku["id"], "quantity": 1}],
                                                 "payments": [{"method": "mercadopago", "amount_cents": 23200}]})
    assert r.status_code in (400, 422)
    order = await _place(anon, sku, me, pay_online=False)
    assert (await client.post(f"/api/v1/orders/{order['id']}/pickup", json={"payments": []})).status_code == 422



async def _paid_order(anon, client, fake, qty=2):
    sku, me = await _setup(anon, client)
    order = await _place(anon, sku, me, qty=qty)
    oid = order["payment"]["checkout_url"].split("order_id=")[1]
    fake.pay(oid, "processed", "accredited")
    await _hook(anon, oid)
    return sku, me, order, oid


async def test_cancel_paid_order_refunds_to_card(anon, client, fake, outbox):
    sku, me, order, oid = await _paid_order(anon, client, fake)
    r = await client.post(f"/api/v1/orders/{order['id']}/cancel-paid", json={"refund_to": "mercadopago"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "cancelled" and r.json()["payment_status"] == "refunded"
    assert fake.refunds == [(oid, {})]                                   # total refund
    s = (await client.get(f"/api/v1/skus/{sku['id']}")).json()
    assert s["reserved_quantity"] == 0 and s["online_quantity"] == 5
    msg = outbox.messages()[-1]
    assert msg["X-Template"] == "order_cancelled" and "Mercado Pago a tu tarjeta" in msg.get_body(("plain",)).get_content()
    assert (await client.post(f"/api/v1/orders/{order['id']}/cancel-paid", json={"refund_to": "mercadopago"})).status_code == 409


async def test_cancel_paid_order_as_store_credit(anon, client, fake):
    sku, me, order, oid = await _paid_order(anon, client, fake)
    r = await client.post(f"/api/v1/orders/{order['id']}/cancel-paid", json={"refund_to": "store_credit"})
    assert r.status_code == 200 and fake.refunds == []
    from app.models.customer import Customer
    async with __import__("app.database", fromlist=["x"]).async_session() as s:
        c = await s.get(Customer, order["customer_id"])
        assert c.credit_balance_cents == order["total_cents"]


async def test_cancelling_unpaid_online_order_cancels_mp_order(anon, client, fake):
    sku, me = await _setup(anon, client)
    order = await _place(anon, sku, me)
    oid = order["payment"]["checkout_url"].split("order_id=")[1]
    assert (await client.patch(f"/api/v1/orders/{order['id']}/status", params={"status": "cancelled"})).status_code == 200
    assert fake.orders[oid]["status"] == "canceled"


async def test_return_of_online_sale_refunds_part_through_mp(anon, client, fake, db):
    from app.settings_registry import set_setting
    sku, me, order, oid = await _paid_order(anon, client, fake)
    out = (await client.post(f"/api/v1/orders/{order['id']}/pickup", json={"payments": []})).json()
    sale = (await client.get(f"/api/v1/sales/{out['sale_id']}")).json()
    line = sale["lines"][0]
    # a sale paid by MP can't be voided, and can't be refunded in cash
    assert (await client.post(f"/api/v1/sales/{sale['id']}/void", json={"reason": "x"})).status_code in (409, 422)
    r = await client.post(f"/api/v1/sales/{sale['id']}/returns", json={"refund_method": "mercadopago", "reason": "no le gustó",
                                                                      "lines": [{"sale_line_id": line["id"], "quantity": 1, "restock": True}]})
    assert r.status_code == 201, r.text
    assert fake.refunds == [(oid, {"transactions": [{"id": f"PAY{oid[6:]}", "amount": "232.00"}]})]
    # the owner's «damaged only» rule applies to employees
    await set_setting(db, "returns_damaged_only", True)
    await db.commit()
    policy = (await client.get("/api/v1/sales/return-policy")).json()
    assert policy == {"window_days": 30, "damaged_only": True}
    from app.services import accounts
    await accounts.create_staff(db, "Emp", "emp2@s7.mx", "employee", password="clave-de-empleado")
    await db.commit()
    tok = (await accounts.login(db, "emp2@s7.mx", "clave-de-empleado")).token
    await db.commit()
    h = {"Authorization": f"Bearer {tok}"}
    bad = await anon.post(f"/api/v1/sales/{sale['id']}/returns", headers=h, json={"refund_method": "store_credit",
                          "lines": [{"sale_line_id": line["id"], "quantity": 1, "restock": False}]})
    assert bad.status_code == 409 and "dueño" in bad.text                  # refunds of online sales: owner only
    assert (await anon.post(f"/api/v1/orders/{order['id']}/cancel-paid", headers=h, json={"refund_to": "store_credit"})).status_code == 403
    assert len(fake.refunds) == 1
