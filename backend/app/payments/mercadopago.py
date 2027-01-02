"""Mercado Pago Checkout API on the Orders API (E19).

`POST /v1/orders` in automatic mode: card (token from MercadoPago.js in the browser; card numbers never reach us),
OXXO / PayCash (`ticket`) and SPEI (`clabe`, `bank_transfer`). Cash and transfer orders come back as
`action_required` with a `ticket_url` and stay unpaid until the customer pays or `expiration_time` passes.
Creation can also come back as `processing` with no payment details yet; `get_order` (or the webhook, task 2)
fills them in. Docs: mercadopago.com.mx/developers/es/docs/checkout-api-orders.
"""
from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timedelta

import httpx

from app.config import settings

METHODS = {  # our method -> MP payment_method (card id comes from MercadoPago.js: visa, master, amex, debvisa…)
    "oxxo": {"id": "oxxo", "type": "ticket"},
    "paycash": {"id": "paycash", "type": "ticket"},
    "spei": {"id": "clabe", "type": "bank_transfer"},
}
CARD_TYPES = ("credit_card", "debit_card", "prepaid_card")


class MPError(Exception):
    def __init__(self, status: int, body):
        self.status, self.body = status, body
        super().__init__(f"Mercado Pago {status}: {body}")


def configured() -> bool:
    return bool(settings.mp_access_token)


def is_test_token(token: str | None = None) -> bool:
    return (token or settings.mp_access_token).startswith("TEST-")


def _amount(cents: int) -> str:
    return f"{cents / 100:.2f}"


def order_body(*, amount_cents: int, external_reference: str, email: str, method: str, card: dict | None = None,
               first_name: str | None = None, last_name: str | None = None, pending_days: int | None = None) -> dict:
    """Body for POST /v1/orders. `card` = {token, payment_method_id, type?, installments?} from MercadoPago.js."""
    if method == "card":
        if not card or not card.get("token") or not card.get("payment_method_id"):
            raise ValueError("card payment needs token and payment_method_id")
        pm = {"id": card["payment_method_id"], "type": card.get("type") or "credit_card", "token": card["token"],
              "installments": int(card.get("installments") or 1)}
        if pm["type"] not in CARD_TYPES:
            raise ValueError(f"unknown card type {pm['type']}")
        payment = {"amount": _amount(amount_cents), "payment_method": pm}
    elif method in METHODS:
        # Per-payment expiration is allowed in automatic mode (order-level expiration_time is not).
        payment = {"amount": _amount(amount_cents), "expiration_time": f"P{pending_days or settings.mp_pending_days}D",
                   "payment_method": dict(METHODS[method])}
    else:
        raise ValueError(f"unknown method {method}")
    payer = {"email": email}
    if first_name:
        payer["first_name"] = first_name
    if last_name:
        payer["last_name"] = last_name
    return {"type": "online", "processing_mode": "automatic", "external_reference": external_reference,
            "total_amount": _amount(amount_cents), "payer": payer,
            "config": {"location": {"state_id": settings.mp_state_id}},
            "transactions": {"payments": [payment]}}


class Client:
    """Thin async client. Retries 429 (honoring Retry-After) and 5xx up to `retries` times; the idempotency key makes
    a retried POST safe (MP answers with the original order)."""

    def __init__(self, token: str | None = None, base: str | None = None, transport: httpx.AsyncBaseTransport | None = None,
                 retries: int = 3, sleep=asyncio.sleep):
        self.token = token or settings.mp_access_token
        self.base = (base or settings.mp_api_base).rstrip("/")
        self.transport, self.retries, self.sleep = transport, retries, sleep

    async def _call(self, method: str, path: str, body: dict | None = None, key: str | None = None) -> dict:
        if not self.token:
            raise MPError(0, "TCG_MP_ACCESS_TOKEN is not set")
        headers = {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"}
        if key:
            headers["X-Idempotency-Key"] = key
        async with httpx.AsyncClient(base_url=self.base, transport=self.transport, timeout=20) as http:
            for attempt in range(self.retries + 1):
                r = await http.request(method, path, headers=headers, json=body)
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


def summary(data: dict) -> dict:
    """The fields we keep from an MP order: id, status, first payment's id, ticket URL and reference."""
    pays = ((data.get("transactions") or {}).get("payments") or [])
    p = pays[0] if pays else {}
    pm = p.get("payment_method") or {}
    return {"mp_order_id": data.get("id"), "status": data.get("status"), "status_detail": data.get("status_detail"),
            "mp_payment_id": p.get("id"), "ticket_url": pm.get("ticket_url"),
            "reference": pm.get("barcode_content") or pm.get("reference") or p.get("reference_id"),
            "live_mode": data.get("live_mode")}


def apply(payment, data: dict) -> None:
    """Copy an MP order response onto our `payment` row."""
    s = summary(data)
    for k in ("mp_order_id", "mp_payment_id", "ticket_url", "reference"):
        if s[k]:
            setattr(payment, k, s[k])
    payment.status = s["status"] or payment.status
    payment.status_detail = s["status_detail"]
    if s["live_mode"] is not None:
        payment.live_mode = bool(s["live_mode"])
    payment.raw = json.dumps(data, ensure_ascii=False)[:20000]


async def start_payment(db, order, method: str, email: str, card: dict | None = None, client: Client | None = None,
                        first_name: str | None = None, last_name: str | None = None):
    """Create a `payment` row for `order` and the matching MP order. Returns the row (status = MP's, or `error`).
    The idempotency key is stored before calling MP, so a retry of the same row never charges twice."""
    from app.models.payment import Payment
    p = Payment(order_id=order.id, method=method, amount_cents=order.total_cents, idempotency_key=str(uuid.uuid4()))
    if method != "card":
        p.expires_at = datetime.utcnow() + timedelta(days=settings.mp_pending_days)
    db.add(p)
    await db.flush()
    body = order_body(amount_cents=order.total_cents, external_reference=f"S7-{order.id}", email=email, method=method,
                      card=card, first_name=first_name, last_name=last_name)
    try:
        data = await (client or Client()).create_order(body, p.idempotency_key)
    except MPError as e:
        p.status, p.error = "error", json.dumps(e.body, ensure_ascii=False)[:2000] if not isinstance(e.body, str) else e.body[:2000]
        return p
    apply(p, data)
    return p
