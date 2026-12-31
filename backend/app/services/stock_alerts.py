"""E11 R6: stock alerts («Avísame»).

A customer asks for one variant (printing + finish) or for any printing of the card. The `stock_alerts` job
(every 10 minutes) looks at what is in stock online for each open alert and emails when a matching variant
appears that wasn't in stock at the previous check (`seen`), so restocks, scan batches and returns all count,
without hooking every stock change. One email per customer per run lists every match; the alert is then closed
(`notified_at`) until the customer renews it.

«Any printing» leaves out premium variants: serialized printings, and anything priced above
`stock_alert_premium_multiplier` × the cheapest matching variant. An alert is an explicit request, so it is sent
without marketing consent; every email has a link that removes the alert.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.slugs import card_path
from app.config import secret_key, settings
from app.models.card import Card
from app.models.customer import Customer, StockAlert
from app.models.game import CardSet
from app.models.sku import Sku
from app.services.skus import FINISHES
from app.settings_registry import get_setting

MAX_OPEN_PER_CUSTOMER = 100


class AlertError(ValueError):
    pass


def remove_token(alert_id: int) -> str:
    sig = hmac.new(secret_key().encode(), f"alert:{alert_id}".encode(), hashlib.sha256).hexdigest()[:24]
    return f"{alert_id}.{sig}"


def check_remove_token(token: str) -> int | None:
    try:
        aid = int(token.split(".", 1)[0])
    except ValueError:
        return None
    return aid if hmac.compare_digest(remove_token(aid), token) else None


def remove_url(alert_id: int) -> str:
    return f"{settings.public_base_url.rstrip('/')}/avisos/quitar?t={remove_token(alert_id)}"


def _online():
    return (Sku.available_online.is_(True), Sku.active.is_(True), Sku.online_quantity > 0,
            Sku.quantity > Sku.reserved_quantity, Sku.shelf_price_cents.is_not(None))


async def in_stock(db: AsyncSession, alert: StockAlert) -> dict[str, dict]:
    """Matching variants in stock online now: {"card_id|finish": {card_id, finish, price_cents}} (cheapest copy)."""
    q = select(Sku.card_id, Sku.finish, Sku.shelf_price_cents, Card.treatment_tags).join(Card, Card.id == Sku.card_id) \
        .where(*_online())
    if alert.finish is not None:
        q = q.where(Sku.card_id == alert.card_id, Sku.finish == alert.finish)
    elif alert.print_group:
        q = q.where(Card.game_id == alert.game_id, Card.print_group == alert.print_group)
    else:
        q = q.where(Sku.card_id == alert.card_id)
    found: dict[str, dict] = {}
    for cid, fin, cents, tags in (await db.execute(q)).all():
        key = f"{cid}|{fin}"
        if key not in found or cents < found[key]["price_cents"]:
            found[key] = {"card_id": cid, "finish": fin, "price_cents": cents,
                          "serialized": "serialized" in json.loads(tags or "[]")}
    if alert.finish is None and found:             # any printing: leave out premium variants
        mult = int(await get_setting(db, "stock_alert_premium_multiplier"))
        cheapest = min(v["price_cents"] for v in found.values())
        found = {k: v for k, v in found.items() if not v["serialized"] and v["price_cents"] <= cheapest * mult}
    if alert.max_price_cents is not None:
        found = {k: v for k, v in found.items() if v["price_cents"] <= alert.max_price_cents}
    return found


async def create(db: AsyncSession, customer_id: int, card_id: str, finish: str | None, any_printing: bool,
                 max_price_cents: int | None = None) -> StockAlert:
    card = await db.get(Card, card_id)
    if card is None:
        raise AlertError("carta no encontrada")
    if not any_printing and finish not in FINISHES:
        raise AlertError("acabado no válido")
    if max_price_cents is not None and max_price_cents <= 0:
        raise AlertError("el precio máximo debe ser mayor a cero")
    open_ = (await db.execute(select(StockAlert).where(StockAlert.customer_id == customer_id,
                                                        StockAlert.notified_at.is_(None),
                                                        StockAlert.removed_at.is_(None)))).scalars().all()
    for a in open_:                                  # same request again: update it rather than duplicate
        if (any_printing and a.finish is None and a.print_group == card.print_group and a.print_group) or \
                (not any_printing and a.card_id == card_id and a.finish == finish):
            a.max_price_cents = max_price_cents
            return a
    if len(open_) >= MAX_OPEN_PER_CUSTOMER:
        raise AlertError(f"ya tienes {MAX_OPEN_PER_CUSTOMER} avisos activos; quita alguno")
    alert = StockAlert(customer_id=customer_id, card_id=card_id, finish=None if any_printing else finish,
                       print_group=card.print_group if any_printing else None, game_id=card.game_id,
                       max_price_cents=max_price_cents)
    alert.seen = json.dumps(sorted(await in_stock(db, alert)))   # what's already in stock doesn't count
    db.add(alert)
    await db.flush()
    return alert


async def describe(db: AsyncSession, alerts: list[StockAlert]) -> list[dict]:
    cards = {c.id: c for c in (await db.execute(select(Card).where(Card.id.in_({a.card_id for a in alerts})))).scalars()} \
        if alerts else {}
    sets = {s.id: s for s in (await db.execute(select(CardSet).where(
        CardSet.id.in_({c.set_id for c in cards.values()})))).scalars()} if cards else {}
    from app.catalog.treatments import split_name
    out = []
    for a in alerts:
        c = cards.get(a.card_id)
        s = sets.get(c.set_id) if c else None
        name = (c.name_en if c.game_id == "mtg" else split_name(c.game_id, c.name_en)[0]) if c else a.card_id
        out.append({"id": a.id, "card_id": a.card_id, "slug": c.slug if c else None, "finish": a.finish, "any_printing": a.finish is None,
                    "name": name, "set_code": s.code if s else None, "set_name": s.name if s else None,
                    "collector_number": c.collector_number if c else None, "treatment": c.treatment if c else None,
                    "image_url": c.img_small if c else None, "max_price_cents": a.max_price_cents,
                    "created_at": a.created_at.isoformat() if a.created_at else None,
                    "notified_at": a.notified_at.isoformat() if a.notified_at else None})
    return out


async def run(db: AsyncSession, now: datetime | None = None) -> dict:
    """Check every open alert; one email per customer listing what arrived. Caller commits."""
    from app import email
    now = now or datetime.utcnow()
    alerts = (await db.execute(select(StockAlert).where(StockAlert.notified_at.is_(None), StockAlert.removed_at.is_(None))
                               .order_by(StockAlert.customer_id, StockAlert.id))).scalars().all()
    out = {"checked": len(alerts), "emails": 0, "alerts_notified": 0, "failed": 0}
    hits: dict[int, list[tuple[StockAlert, list[dict]]]] = {}
    for a in alerts:
        now_in = await in_stock(db, a)
        new = [v for k, v in now_in.items() if k not in set(json.loads(a.seen or "[]"))]
        a.seen = json.dumps(sorted(now_in))
        if new:
            hits.setdefault(a.customer_id, []).append((a, new))
    cards: dict[str, Card] = {}
    for cid, items in hits.items():
        c = await db.get(Customer, cid)
        if c is None or not c.is_active or c.anonymized_at is not None:
            continue
        lines, listed = [], set()
        for a, new in items:
            for v in sorted(new, key=lambda v: v["price_cents"]):
                if (v["card_id"], v["finish"]) in listed:      # matched by a variant alert and an «any printing» one
                    continue
                listed.add((v["card_id"], v["finish"]))
                card = cards.get(v["card_id"]) or await db.get(Card, v["card_id"])
                cards[v["card_id"]] = card
                lines.append({"name": card.name_en, "number": card.collector_number, "set": card.set_id.split(":", 1)[-1].upper(),
                              "finish": v["finish"], "price_cents": v["price_cents"],
                              "url": settings.public_base_url.rstrip('/') + card_path(card.slug, card.id, v["finish"]),
                              "remove": remove_url(a.id)})
        ok = await email.send(db, c.email, "stock_alert", c.locale or "es", name=c.name, items=lines,
                              url=f"{settings.public_base_url.rstrip('/')}/cuenta")
        out["emails" if ok else "failed"] += 1
        if ok:
            for a, _ in items:
                a.notified_at = now
                out["alerts_notified"] += 1
    await db.flush()
    return out


async def demand(db: AsyncSession, limit: int = 50) -> list[dict]:
    """Staff: the most wanted cards (open alerts), grouped by card for variant alerts and by card group for
    «any printing»."""
    from sqlalchemy import func
    rows = (await db.execute(select(StockAlert.card_id, StockAlert.finish, func.count(), func.min(StockAlert.created_at))
                             .where(StockAlert.notified_at.is_(None), StockAlert.removed_at.is_(None))
                             .group_by(StockAlert.card_id, StockAlert.finish)
                             .order_by(func.count().desc()).limit(limit))).all()
    fake = [StockAlert(id=0, card_id=cid, finish=fin) for cid, fin, _, _ in rows]
    desc = await describe(db, fake)
    return [{**d, "id": None, "customers": n, "since": since.isoformat() if since else None}
            for d, (_, _, n, since) in zip(desc, rows)]
