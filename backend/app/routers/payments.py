"""E19: Mercado Pago webhook and the public payment options.

The webhook is public (Mercado Pago calls it) and authenticated by MP's own mechanism: the `x-signature` HMAC with
the app's secret signature. Without `TCG_MP_WEBHOOK_SECRET` every notification is rejected (the `mp_reconcile` job
and the order page still keep orders in step by asking MP). A valid notification is stored, answered at once, and
then acted on by GET /v1/orders/{id}; the body itself is never trusted.
"""
import json
import logging
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import async_session, get_db
from app.models.payment import Payment, PaymentEvent
from app.payments import mercadopago as mp
from app.payments import service as pay_svc
from app.settings_registry import get_setting

log = logging.getLogger(__name__)
public_router = APIRouter(prefix="/api/v1/public/payments", tags=["payments"])


@public_router.get("/options")
async def options(db: AsyncSession = Depends(get_db)):
    return {"mercadopago": mp.configured(), "max_installments": int(await get_setting(db, "mp_max_installments")),
            "allow_cash": bool(await get_setting(db, "mp_allow_cash")), "allow_spei": bool(await get_setting(db, "mp_allow_spei")), "pending_days": int(await get_setting(db, "mp_pending_days"))}


async def process_event(event_id: int, session_factory=async_session, client: mp.Client | None = None) -> str:
    """Background half of the webhook: GET the MP order and sync our payment. Returns what happened."""
    async with session_factory() as db:
        ev = await db.get(PaymentEvent, event_id)
        p = (await db.execute(select(Payment).where(Payment.mp_order_id == ev.data_id))).scalars().first() if ev.data_id else None
        if p is None:
            result = "unknown order"
        else:
            try:
                result = "changed" if await pay_svc.refresh(db, p, client) else "no change"
            except mp.MPError as e:
                result = f"error {e.status}"
        ev.processed_at, ev.result = datetime.utcnow(), result
        await db.commit()
        return result


@public_router.post("/mp/webhook")
async def mp_webhook(request: Request, background: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    q = request.query_params
    data_id = q.get("data.id")
    raw = (await request.body())[:20000]
    try:
        body = json.loads(raw or b"{}")
    except ValueError:
        body = {}
    if not data_id and isinstance(body.get("data"), dict):
        data_id = body["data"].get("id")
    topic = q.get("type") or body.get("type")
    ok = mp.verify_signature(request.headers.get("x-signature"), request.headers.get("x-request-id"), q.get("data.id"),
                             settings.mp_webhook_secret)
    ev = PaymentEvent(topic=topic, action=body.get("action"), data_id=data_id, request_id=request.headers.get("x-request-id"),
                      signature_ok=ok, body=raw.decode("utf-8", "replace"))
    db.add(ev)
    await db.commit()
    if not ok:
        log.warning("mercadopago webhook rejected (signature), data.id=%s request-id=%s", data_id, ev.request_id)
        return JSONResponse({"detail": "invalid signature"}, status_code=401)
    if topic == "order" and data_id:
        background.add_task(process_event, ev.id)
    return {"ok": True}
