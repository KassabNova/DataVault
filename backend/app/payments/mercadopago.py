"""Mercado Pago Checkout Pro on the Orders API (E19).

We create an order (`POST /v1/orders`, `processing_mode: manual`) and send the customer to its `checkout_url`.
Mercado Pago's page collects the card (with 3DS), OXXO / cash, SPEI, Mercado Pago balance and months; we never see
card data. The customer comes back to `success_url` / `pending_url` / `failure_url`, but the paid state comes only
from the webhook and a GET to `/v1/orders/{id}` (task 2), never from that redirect.

Test credentials also start with APP_USR-; a test seller's `/users/me` carries the tag `test_user` and its order ids
start with ORDTST. Docs: mercadopago.com.mx/developers/es/docs/checkout-pro-orders.
"""
from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timedelta

import httpx

from app.config import settings

PAYMENT_TYPES = ("credit_card", "debit_card", "prepaid_card", "ticket", "bank_transfer", "atm", "account_money", "wallet")


class MPError(Exception):
    def __init__(self, status: int, body):
        self.status, self.body = status, body
        super().__init__(f"Mercado Pago {status}: {body}")


def configured() -> bool:
    return bool(settings.mp_access_token)


def _amount(cents: int) -> str:
    return f"{cents / 100:.2f}"


def order_body(*, amount_cents: int, external_reference: str, email: str, items: list[dict] | None = None,
               return_url: str | None = None, max_installments: int = 1, allow_cash: bool = True, allow_spei: bool = True,
               pending_days: int = 3, hold_days: int | None = None, description: str | None = None,
               binary: bool = False) -> dict:
    """Body for POST /v1/orders (Checkout Pro). `items` = [{title, quantity, unit_price_cents}]; they are sent only
    when they add up to the total (discounts can make them differ), otherwise MP shows the description alone.

    - `max_installments` caps the months a credit card can pick (MP has no way to drop a middle option).
    - `allow_cash=False` excludes OXXO / convenience stores (`ticket`, `atm`); `allow_spei=False` excludes SPEI
      (`bank_transfer`). With both off every online payment is approved or declined at once.
    - `pending_days` is how long an OXXO / SPEI payment can be paid (`default_payment_due_date`).
    - `hold_days` is how long the checkout link stays usable (`expiration_time`); defaults to `pending_days`.
    - `binary` = `capture_mode: automatic`: a card is approved or rejected on the spot (the customer can retry on MP's
      page). Without it (`automatic_async`) a declined or doubtful card can sit in `processing` for hours.
    """
    body: dict = {"type": "online", "processing_mode": "manual", "external_reference": external_reference,
                  "total_amount": _amount(amount_cents), "payer": {"email": email},
                  "expiration_time": f"P{hold_days or pending_days}D",
                  "config": {"default_payment_due_date": f"P{pending_days}D",
                             "payment_method": {"max_installments": max(1, int(max_installments))}}}
    if binary:
        body["capture_mode"] = "automatic"
    if description:
        body["description"] = description[:250]
    if items and sum(i["quantity"] * i["unit_price_cents"] for i in items) == amount_cents:
        body["items"] = [{"title": i["title"][:250], "quantity": i["quantity"], "unit_price": _amount(i["unit_price_cents"])}
                         for i in items]
    blocked = ([] if allow_cash else ["ticket", "atm"]) + ([] if allow_spei else ["bank_transfer"])
    if blocked:
        body["config"]["payment_method"]["not_allowed_types"] = blocked
    if return_url:
        body["config"]["online"] = {"success_url": return_url, "pending_url": return_url, "failure_url": return_url,
                                    "auto_return": "all"}
    return body


class Client:
    """Thin async client. Retries 429 (honoring Retry-After) and 5xx up to `retries` times; the idempotency key makes
    a retried POST safe (MP answers with the original order)."""

    def __init__(self, token: str | None = None, base: str | None = None, transport: httpx.AsyncBaseTransport | None = None,
                 retries: int = 3, sleep=asyncio.sleep):
        self.token = settings.mp_access_token if token is None else token
        self.base = (base or settings.mp_api_base).rstrip("/")
        self.transport, self.retries, self.sleep = transport, retries, sleep

    async def _call(self, method: str, path: str, body: dict | None = None, key: str | None = None):
        if not self.token:
            raise MPError(0, "TCG_MP_ACCESS_TOKEN is not set")
        headers = {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"}
        if key:
            headers["X-Idempotency-Key"] = key
        async with httpx.AsyncClient(base_url=self.base, transport=self.transport, timeout=20) as http:
            for attempt in range(self.retries + 1):
                try:
                    r = await http.request(method, path, headers=headers, json=body)
                except httpx.TransportError as e:       # timeouts, DNS, connection refused
                    if attempt < self.retries:
                        await self.sleep(2 ** attempt)
                        continue
                    raise MPError(0, f"network: {e}") from e
                if (r.status_code == 429 or r.status_code >= 500) and attempt < self.retries:
                    wait = r.headers.get("Retry-After")
                    await self.sleep(min(float(wait), 30) if wait and wait.replace(".", "", 1).isdigit() else 2 ** attempt)
                    continue
                try:
                    data = r.json()
                except ValueError:
                    data = r.text
                if r.status_code >= 400:
                    raise MPError(r.status_code, data)
                return data
        raise MPError(0, "unreachable")

    async def create_order(self, body: dict, idempotency_key: str) -> dict:
        return await self._call("POST", "/v1/orders", body, idempotency_key)

    async def get_order(self, mp_order_id: str) -> dict:
        return await self._call("GET", f"/v1/orders/{mp_order_id}")

    async def refund(self, mp_order_id: str, idempotency_key: str, amount_cents: int | None = None,
                     mp_payment_id: str | None = None) -> dict:
        """Total refund (`{}`) or partial (that transaction and amount). MP allows 180 days after approval and needs
        enough balance in our account; the same key returns the original answer."""
        body: dict = {}
        if amount_cents is not None:
            body = {"transactions": [{"id": mp_payment_id, "amount": _amount(amount_cents)}]}
        return await self._call("POST", f"/v1/orders/{mp_order_id}/refund", body, idempotency_key)

    async def cancel(self, mp_order_id: str, idempotency_key: str) -> dict:
        """Cancel an order nobody has paid yet, so its checkout link can't be paid later."""
        return await self._call("POST", f"/v1/orders/{mp_order_id}/cancel", None, idempotency_key)

    async def get_payment(self, payment_number: str) -> dict:
        """The payment behind an order transaction (`reference_id`, the «Operación #» the buyer sees). Carries
        `fee_details` (what MP charges us) and `transaction_details.net_received_amount`."""
        return await self._call("GET", f"/v1/payments/{payment_number}")

    async def is_test_account(self) -> bool:
        """True when the token belongs to a Mercado Pago test user (tag `test_user`)."""
        me = await self._call("GET", "/users/me")
        return "test_user" in (me.get("tags") or [])


def summary(data: dict) -> dict:
    """The fields we keep from an MP order: id, status, checkout URL, and the first payment once there is one."""
    pays = ((data.get("transactions") or {}).get("payments") or [])
    # with retries on MP's page an order holds one payment per attempt; the last attempt is the one that counts
    p = max(pays, key=lambda x: x.get("attempt_number") or 0) if pays else {}
    pm = p.get("payment_method") or {}
    return {"mp_order_id": data.get("id"), "status": data.get("status"), "status_detail": data.get("status_detail"),
            "payment_status": p.get("status"), "payment_status_detail": p.get("status_detail"),
            "payment_number": str(p.get("reference_id") or "") or None,
            "checkout_url": data.get("checkout_url"), "mp_payment_id": p.get("id"), "payment_type": pm.get("type"),
            "ticket_url": pm.get("ticket_url"), "reference": pm.get("barcode_content") or pm.get("reference"),
            "live_mode": data.get("live_mode")}


def apply(payment, data: dict) -> None:
    """Copy an MP order response onto our `payment` row."""
    s = summary(data)
    for k in ("mp_order_id", "mp_payment_id", "checkout_url", "ticket_url", "reference"):
        if s[k]:
            setattr(payment, k, s[k])
    if s["payment_type"]:
        payment.method = s["payment_type"]
    payment.status = s["status"] or payment.status
    payment.status_detail = s["status_detail"]
    if s["live_mode"] is not None:
        payment.live_mode = bool(s["live_mode"])
    payment.raw = json.dumps(data, ensure_ascii=False)[:20000]
    payment.updated_at = datetime.utcnow()      # explicit, so the ORM's onupdate doesn't leave it unloaded


async def start_payment(db, order, email: str, client: Client | None = None):
    """Create a `payment` row for `order` and its Checkout Pro order; returns the row with `checkout_url` set, or
    status `error`. The idempotency key is saved before calling MP, so retrying the same row never makes two."""
    from sqlalchemy import select

    from app.models.payment import Payment
    from app.models.sku import OrderLine
    from app.settings_registry import get_setting

    pending = int(await get_setting(db, "mp_pending_days"))
    p = Payment(order_id=order.id, method="checkout_pro", amount_cents=order.total_cents, idempotency_key=str(uuid.uuid4()),
                expires_at=datetime.utcnow() + timedelta(days=pending), created_at=datetime.utcnow(), updated_at=datetime.utcnow())
    db.add(p)
    await db.flush()
    lines = (await db.execute(select(OrderLine).where(OrderLine.order_id == order.id))).scalars().all()
    body = order_body(
        amount_cents=order.total_cents, external_reference=f"S7-{order.id}", email=email,
        items=[{"title": ln.description, "quantity": ln.quantity, "unit_price_cents": ln.unit_price_cents} for ln in lines],
        return_url=f"{settings.public_base_url.rstrip('/')}/mis-pedidos/{order.id}",
        max_installments=int(await get_setting(db, "mp_max_installments")),
        allow_cash=bool(await get_setting(db, "mp_allow_cash")), allow_spei=bool(await get_setting(db, "mp_allow_spei")),
        pending_days=pending,
        binary=bool(await get_setting(db, "mp_binary_mode")),
        description=f"Pedido #{order.id} · Sector Seven")
    try:
        data = await (client or Client()).create_order(body, p.idempotency_key)
    except MPError as e:
        p.status, p.updated_at = "error", datetime.utcnow()
        p.error = (f"HTTP {e.status}: " + (e.body if isinstance(e.body, str) else json.dumps(e.body, ensure_ascii=False)))[:2000]
        return p
    apply(p, data)
    return p


def _signature_parts(header: str) -> tuple[str | None, dict]:
    ts, hashes = None, {}
    for part in (header or "").split(","):
        k, _, v = part.partition("=")
        k, v = k.strip().lower(), v.strip()
        if k == "ts" and v:
            ts = v
        elif k.startswith("v") and k[1:].isdigit() and v:
            hashes[k] = v
    return ts, hashes


def signature_manifest(data_id: str | None, request_id: str | None, ts: str) -> str:
    """`id:<data.id>;request-id:<x-request-id>;ts:<ts>;` with empty pairs left out, as Mercado Pago's SDKs build it
    (mercadopago 3.7.0 `webhook/validator.py`); `data.id` is used exactly as received in the query string."""
    parts = [f"id:{data_id}"] if data_id else []
    if request_id:
        parts.append(f"request-id:{request_id}")
    parts.append(f"ts:{ts}")
    return ";".join(parts) + ";"


def sign(secret: str, data_id: str | None, request_id: str | None, ts: str) -> str:
    """The `x-signature` header MP would send (used by tests and the local replay)."""
    import hashlib
    import hmac
    mac = hmac.new(secret.encode(), signature_manifest(data_id, request_id, ts).encode(), hashlib.sha256).hexdigest()
    return f"ts={ts},v1={mac}"


def verify_signature(x_signature: str | None, x_request_id: str | None, data_id: str | None, secret: str) -> bool:
    """HMAC-SHA256 check of a webhook; False on anything missing or malformed. No secret = always False."""
    import hashlib
    import hmac
    if not secret or not x_signature:
        return False
    ts, hashes = _signature_parts(x_signature)
    if not ts or not ts.isdigit() or "v1" not in hashes:
        return False
    data_id = (data_id or "").strip() or None
    request_id = (x_request_id or "").strip() or None
    mac = hmac.new(secret.encode(), signature_manifest(data_id, request_id, ts).encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(mac, hashes["v1"])
