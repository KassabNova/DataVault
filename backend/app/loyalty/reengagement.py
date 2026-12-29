"""Re-engagement emails (E2 R9) and one-click unsubscribe.

A customer who opted in gets one email when their days since last activity
reach each step (default 60, 120, 180). `marketing_send` is unique per
(customer, step, activity_since), so a step is never sent twice for the same
quiet period; new activity starts a new period. A customer who comes back
after several steps gets only the latest step due, not a backlog.
"""
from __future__ import annotations

import hashlib
import hmac
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import secret_key, settings
from app.models.customer import Customer, MarketingSend
from app.settings_registry import get_setting


def steps(raw: str) -> list[int]:
    return sorted({int(x) for x in (raw or "").replace(" ", "").split(",") if x.isdigit() and int(x) > 0})


def step_due(days: int, step_list: list[int], sent: set[int]) -> int | None:
    """Pure: the largest step reached and not yet sent in this quiet period."""
    reached = [s for s in step_list if s <= days]
    return reached[-1] if reached and reached[-1] not in sent else None


def unsubscribe_token(customer_id: int) -> str:
    sig = hmac.new(secret_key().encode(), f"unsub:{customer_id}".encode(), hashlib.sha256).hexdigest()[:24]
    return f"{customer_id}.{sig}"


def check_unsubscribe(token: str) -> int | None:
    try:
        cid = int(token.split(".", 1)[0])
    except ValueError:
        return None
    return cid if hmac.compare_digest(unsubscribe_token(cid), token) else None


def unsubscribe_url(customer_id: int) -> str:
    return f"{settings.public_base_url.rstrip('/')}/baja?t={unsubscribe_token(customer_id)}"


async def run(db: AsyncSession, now: datetime | None = None) -> dict:
    from app import email
    now = now or datetime.utcnow()
    step_list = steps(await get_setting(db, "reengagement_steps_days"))
    need_balance = bool(await get_setting(db, "reengagement_require_balance"))
    out = {"checked": 0, "sent": 0, "failed": 0}
    if not step_list:
        return out
    rows = (await db.execute(select(Customer).where(Customer.marketing_opt_in.is_(True), Customer.is_active.is_(True),
                                                    Customer.anonymized_at.is_(None)))).scalars().all()
    for c in rows:
        out["checked"] += 1
        since = c.last_activity_at or c.created_at
        if since is None or (need_balance and c.credit_balance_cents <= 0 and c.points_balance_cents <= 0):
            continue
        sent = set((await db.execute(select(MarketingSend.step_days).where(
            MarketingSend.customer_id == c.id, MarketingSend.kind == "reengagement",
            MarketingSend.activity_since == since))).scalars())
        step = step_due((now - since).days, step_list, sent)
        if step is None:
            continue
        ok = await email.send(db, c.email, "reengagement", c.locale or "es", name=c.name, url=settings.public_base_url,
                              days=step, credit_cents=c.credit_balance_cents, points=int(c.points_balance_cents / 100),
                              unsubscribe=unsubscribe_url(c.id))
        db.add(MarketingSend(customer_id=c.id, kind="reengagement", step_days=step, activity_since=since))
        c.reengagement_step, c.reengagement_since = step, since
        out["sent" if ok else "failed"] += 1
    await db.flush()
    return out
