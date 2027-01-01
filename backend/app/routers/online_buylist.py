"""E14 online buylist. Public: offers and the customer's quotes. Staff: quotes at the counter, «Buscamos».
No response here carries a market price (owner rule)."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import email
from app.buylist import online
from app.config import settings
from app.database import get_db
from app.models.card import Card
from app.models.customer import Customer
from app.models.game import CardSet
from app.models.scan import BuylistQuote, BuylistWanted
from app.security.deps import Actor, actor, require_customer, require_owner
from app.services import trade_ins
from app.services.audit import log_action
from app.settings_registry import get_setting
from app.store_time import store_tz

public_router = APIRouter(prefix="/api/v1/public/buylist", tags=["buylist"])
router = APIRouter(prefix="/api/v1/buylist", tags=["buylist"])          # staff (mounted in main)


def _local(d: datetime) -> str:
    return d.replace(tzinfo=timezone.utc).astimezone(store_tz()).strftime("%d/%m/%Y %H:%M")


# --- public ------------------------------------------------------------------

class LineIn(BaseModel):
    card_id: str
    finish: str = "normal"
    condition: str = "NM"
    language: str = "en"
    quantity: int = Field(1, ge=1, le=999)


class LinesIn(BaseModel):
    lines: list[LineIn]
    note: str | None = Field(None, max_length=500)


@public_router.get("/status")
async def status(db: AsyncSession = Depends(get_db)):
    return {"enabled": bool(await get_setting(db, "buylist_online_enabled")),
            "quote_days": int(await get_setting(db, "buylist_quote_days")),
            "max_per_card": int(await get_setting(db, "buylist_max_per_card")),
            "credit_bonus_pct": int(await get_setting(db, "buylist_credit_bonus_pct")),
            "conditions": {c: int(await get_setting(db, f"buylist_condition_{c.lower()}_pct")) for c in ("NM", "LP", "MP", "HP", "DMG")}}


async def _require_enabled(db):
    if not await get_setting(db, "buylist_online_enabled"):
        raise HTTPException(409, "las compras en línea están en pausa")


@public_router.get("/offers")
async def offers_search(q: str | None = None, game: str | None = None, condition: str = "NM", language: str = "en",
                        page: int = Query(1, ge=1, le=200), db: AsyncSession = Depends(get_db)):
    await _require_enabled(db)
    if condition.upper() not in ("NM", "LP", "MP", "HP", "DMG"):
        raise HTTPException(422, "condición inválida")
    return await online.search(db, q, game, condition, language, page)


@public_router.get("/offer/{card_id:path}")
async def one_offer(card_id: str, finish: str = "normal", condition: str = "NM", language: str = "en",
                    db: AsyncSession = Depends(get_db)):
    await _require_enabled(db)
    try:
        return await online.offer(db, card_id, finish, condition, language)
    except LookupError:
        raise HTTPException(404, "carta no encontrada")
    except ValueError as e:
        raise HTTPException(422, str(e))


@public_router.post("/prices")
async def price_list(body: LinesIn, db: AsyncSession = Depends(get_db)):
    """Offers for a list kept in the browser (before sending), so totals stay current."""
    await _require_enabled(db)
    out = []
    for ln in body.lines[:online.MAX_LINES]:
        try:
            out.append(await online.offer(db, ln.card_id, ln.finish, ln.condition, ln.language))
        except (LookupError, ValueError):
            out.append({"card_id": ln.card_id, "finish": ln.finish, "condition": ln.condition, "language": ln.language,
                        "offer_cents": 0, "credit_offer_cents": 0, "excluded_reason": "no disponible", "max_quantity": 0})
    return out


@public_router.get("/quotes")
async def my_quotes(db: AsyncSession = Depends(get_db), customer: Customer = Depends(require_customer)):
    rows = (await db.execute(select(BuylistQuote).where(BuylistQuote.customer_id == customer.id)
                             .order_by(BuylistQuote.id.desc()).limit(50))).scalars().all()
    return [await online.to_dict(db, q) for q in rows]


@public_router.post("/quotes", status_code=201)
async def send_quote(body: LinesIn, db: AsyncSession = Depends(get_db), customer: Customer = Depends(require_customer)):
    try:
        q = await online.create_quote(db, customer, [ln.model_dump() for ln in body.lines], body.note)
    except online.QuoteError as e:
        raise HTTPException(422, str(e))
    d = await online.to_dict(db, q)
    await email.send(db, customer.email, "buylist_quote", customer.locale or "es", name=customer.name, quote=d,
                     valid_until=_local(q.valid_until), url=f"{settings.public_base_url.rstrip('/')}/cuenta#ventas")
    await db.commit()
    return d


async def _mine(db, qid: int, customer: Customer) -> BuylistQuote:
    q = await db.get(BuylistQuote, qid)
    if q is None or q.customer_id != customer.id:
        raise HTTPException(404, "cotización no encontrada")
    return q


@public_router.get("/quotes/{qid}")
async def my_quote(qid: int, db: AsyncSession = Depends(get_db), customer: Customer = Depends(require_customer)):
    return await online.to_dict(db, await _mine(db, qid, customer))


@public_router.post("/quotes/{qid}/cancel")
async def cancel_mine(qid: int, db: AsyncSession = Depends(get_db), customer: Customer = Depends(require_customer)):
    q = await _mine(db, qid, customer)
    try:
        await online.cancel_by_customer(db, q)
    except online.QuoteError as e:
        raise HTTPException(409, str(e))
    await db.commit()
    return await online.to_dict(db, q)


@public_router.get("/wanted")
async def wanted_public(db: AsyncSession = Depends(get_db)):
    """«Buscamos»: what the store is looking for (names only; offers come from /offers)."""
    return await _wanted_rows(db)


# --- staff -------------------------------------------------------------------

@router.get("/quotes")
async def list_quotes(status: str | None = None, q: str | None = None, page: int = Query(1, ge=1),
                      db: AsyncSession = Depends(get_db)):
    stmt = select(BuylistQuote).join(Customer, Customer.id == BuylistQuote.customer_id)
    if status and status != "all":
        stmt = stmt.where(BuylistQuote.status == status)
    if q and q.strip():
        t = q.strip().lstrip("#")
        conds = [Customer.name.ilike(f"%{t}%"), Customer.email.ilike(f"%{t}%")]
        if t.isdigit():
            conds.append(BuylistQuote.id == int(t))
        stmt = stmt.where(or_(*conds))
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar()
    rows = (await db.execute(stmt.order_by(BuylistQuote.id.desc()).offset((page - 1) * 50).limit(50))).scalars().all()
    out = []
    for r in rows:
        cu = await db.get(Customer, r.customer_id)
        out.append({"id": r.id, "status": r.status, "customer": {"id": cu.id, "name": cu.name, "email": cu.email} if cu else None,
                    "cash_total_cents": r.cash_total_cents, "credit_total_cents": r.credit_total_cents,
                    "valid_until": r.valid_until.isoformat(), "valid": r.valid_until >= datetime.utcnow(),
                    "trade_in_id": r.trade_in_id, "created_at": r.created_at.isoformat() if r.created_at else None})
    return {"items": out, "total": total}


@router.get("/quotes/{qid}")
async def get_quote(qid: int, db: AsyncSession = Depends(get_db)):
    q = await db.get(BuylistQuote, qid)
    if q is None:
        raise HTTPException(404, "cotización no encontrada")
    return await online.to_dict(db, q, staff=True)


@router.post("/quotes/{qid}/open")
async def open_quote(qid: int, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    q = await db.get(BuylistQuote, qid)
    if q is None:
        raise HTTPException(404, "cotización no encontrada")
    try:
        trade = await online.open_at_counter(db, q, who.staff.id if who.staff else None)
    except (online.QuoteError, trade_ins.TradeInError) as e:
        raise HTTPException(409, str(e))
    await log_action(db, "buylist_quote", q.id, "open", {"trade_in_id": trade.id}, user=who.label, actor=who)
    await db.commit()
    return {"trade_in_id": trade.id}


async def _wanted_rows(db) -> list[dict]:
    out = []
    for w in (await db.execute(select(BuylistWanted).order_by(BuylistWanted.id.desc()))).scalars():
        card = await db.get(Card, w.card_id) if w.card_id else None
        cset = await db.get(CardSet, w.set_id or (card.set_id if card else "")) if (w.set_id or card) else None
        out.append({"id": w.id, "card_id": w.card_id, "set_id": w.set_id, "name": card.name_en if card else (cset.name if cset else None),
                    "set_name": cset.name if cset else None, "set_code": cset.code if cset else None,
                    "number": card.collector_number if card else None, "game_id": (card.game_id if card else cset.game_id if cset else None),
                    "image": (card.local_thumb or card.image_url_small) if card else None, "slug": card.slug if card else (cset.slug if cset else None),
                    "bonus_pct": w.bonus_pct, "full_market": w.full_market, "wanted_qty": w.wanted_qty, "note": w.note})
    return out


@router.get("/wanted")
async def list_wanted(db: AsyncSession = Depends(get_db)):
    return await _wanted_rows(db)


class WantedIn(BaseModel):
    card_id: str | None = None
    set_id: str | None = None
    bonus_pct: int = Field(0, ge=0, le=100)
    full_market: bool = False
    wanted_qty: int | None = Field(None, ge=1, le=999)
    note: str | None = Field(None, max_length=200)


@router.post("/wanted", status_code=201, dependencies=[Depends(require_owner)])
async def add_wanted(body: WantedIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    if bool(body.card_id) == bool(body.set_id):
        raise HTTPException(422, "una carta o un set")
    if body.card_id and await db.get(Card, body.card_id) is None or body.set_id and await db.get(CardSet, body.set_id) is None:
        raise HTTPException(404, "no encontrado")
    dup = (await db.execute(select(BuylistWanted).where(BuylistWanted.card_id == body.card_id if body.card_id
                                                        else BuylistWanted.set_id == body.set_id))).scalar_one_or_none()
    w = dup or BuylistWanted(card_id=body.card_id, set_id=body.set_id)
    w.bonus_pct, w.wanted_qty, w.note = (0 if body.full_market else body.bonus_pct), body.wanted_qty, (body.note or "").strip() or None
    w.full_market = body.full_market
    db.add(w)
    await db.flush()
    await log_action(db, "buylist_wanted", w.id, "set", body.model_dump(), user=who.label, actor=who)
    await db.commit()
    return {"id": w.id}


@router.delete("/wanted/{wid}", status_code=204, dependencies=[Depends(require_owner)])
async def remove_wanted(wid: int, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    w = await db.get(BuylistWanted, wid)
    if w is None:
        raise HTTPException(404, "no encontrado")
    await db.delete(w)
    await log_action(db, "buylist_wanted", wid, "remove", {}, user=who.label, actor=who)
    await db.commit()
