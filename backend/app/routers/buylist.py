"""Buylist and trade-ins (E6 R2). Staff routes; exclusions are owner-only."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.buylist import offers
from app.database import get_db
from app.models.account import StaffUser
from app.models.card import Card
from app.models.scan import BuylistExclusion, TradeIn
from app.security.deps import Actor, actor, require_owner, require_staff
from app.services import inventory
from app.services import trade_ins as svc
from app.services.audit import log_action
from app.settings_registry import get_setting

router = APIRouter(prefix="/api/v1", tags=["buylist"])


@router.get("/buylist/quote/{card_id:path}")
async def get_quote(card_id: str, condition: str = "NM", language: str = "en", finish: str = "normal",
                    db: AsyncSession = Depends(get_db)):
    try:
        q = await offers.quote(db, card_id, condition, language, finish)
    except LookupError:
        raise HTTPException(404, "Card not found")
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    bonus = 100 if q.full_market else int(await get_setting(db, "buylist_credit_bonus_pct"))
    return {"card_id": q.card_id, "name": q.name, "condition": condition.upper(), "language": language, "finish": finish,
            "market_cents": q.market_cents, "offer_cents": q.suggested_cents,
            "credit_offer_cents": offers.credit_total(q.suggested_cents, bonus), "flagged": q.flagged,
            "excluded_reason": q.excluded_reason, "basis": q.basis, "full_market": q.full_market}


class LineIn(BaseModel):
    card_id: str
    quantity: int = Field(1, ge=1, le=999)
    condition: str = "NM"
    language: str = "en"
    finish: str = "normal"
    offer_cents: int | None = Field(None, ge=0)


class DraftIn(BaseModel):
    lines: list[LineIn] | None = None
    seller_name: str | None = None
    notes: str | None = None
    customer_id: int | None = None


async def _get(db, trade_id: int) -> TradeIn:
    trade = await db.get(TradeIn, trade_id)
    if trade is None:
        raise HTTPException(404, "compra no encontrada")
    return trade


def _fail(exc: Exception):
    raise HTTPException(409 if isinstance(exc, svc.TradeInError) else 422, str(exc))


@router.post("/trade-ins", status_code=201)
async def create(body: DraftIn | None = None, db: AsyncSession = Depends(get_db),
                 staff: StaffUser = Depends(require_staff)):
    trade = await svc.create_draft(db, staff.id)
    if body:
        try:
            await svc.update_draft(db, trade, [svc.LineIn(**l.model_dump()) for l in body.lines] if body.lines is not None else None,
                                   seller_name=body.seller_name, notes=body.notes, customer_id=body.customer_id,
                                   fields=body.model_fields_set - {"lines"})
        except (svc.TradeInError, inventory.InventoryError) as exc:
            await db.rollback()
            _fail(exc)
    await db.commit()
    return await svc.to_dict(db, trade)


@router.put("/trade-ins/{trade_id}")
async def save(trade_id: int, body: DraftIn, db: AsyncSession = Depends(get_db)):
    """Autosave of a draft: lines replace the old ones when given."""
    trade = await _get(db, trade_id)
    try:
        await svc.update_draft(db, trade, [svc.LineIn(**l.model_dump()) for l in body.lines] if body.lines is not None else None,
                               seller_name=body.seller_name, notes=body.notes, customer_id=body.customer_id,
                                   fields=body.model_fields_set - {"lines"})
    except svc.TradeInError as exc:
        await db.rollback()
        _fail(exc)
    await db.commit()
    return await svc.to_dict(db, trade)


@router.get("/trade-ins")
async def list_trade_ins(status: str | None = None, page: int = Query(1, ge=1), per_page: int = Query(50, ge=1, le=200),
                         db: AsyncSession = Depends(get_db)):
    q = select(TradeIn)
    if status:
        q = q.where(TradeIn.status == status)
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = (await db.execute(q.order_by(TradeIn.id.desc()).offset((page - 1) * per_page).limit(per_page))).scalars().all()
    items = []
    for t in rows:
        d = await svc.to_dict(db, t)
        d.pop("lines")
        items.append(d)
    return {"total": total, "items": items}


@router.get("/trade-ins/{trade_id}")
async def get_one(trade_id: int, db: AsyncSession = Depends(get_db)):
    return await svc.to_dict(db, await _get(db, trade_id))


@router.get("/trade-ins/{trade_id}/receipt")
async def receipt(trade_id: int, db: AsyncSession = Depends(get_db)):
    store = {k: await get_setting(db, f"receipt_{k}") for k in ("store_name", "address", "rfc")}
    store["store_name"] = store["store_name"] or await get_setting(db, "store_display_name")
    store["address"] = store["address"] or await get_setting(db, "store_address")
    return {"store": store, "trade": await svc.to_dict(db, await _get(db, trade_id))}


class AcceptIn(BaseModel):
    payout_method: str
    total_cents: int | None = Field(None, ge=0)
    reference: str | None = None
    flags_checked: bool = False


@router.post("/trade-ins/{trade_id}/accept")
async def accept(trade_id: int, body: AcceptIn, db: AsyncSession = Depends(get_db),
                 staff: StaffUser = Depends(require_staff), who: Actor = Depends(actor)):
    trade = await _get(db, trade_id)
    try:
        await svc.accept(db, trade, body.payout_method, staff.id, total_cents=body.total_cents,
                         reference=body.reference, flags_checked=body.flags_checked)
    except (svc.TradeInError, inventory.InventoryError) as exc:
        await db.rollback()
        _fail(exc)
    await log_action(db, "trade_in", trade.id, "accept", {"payout": body.payout_method, "total_cents": trade.total_payout_cents,
                                                          "offer_cents": trade.cash_offer_cents}, actor=who)
    await db.commit()
    return await svc.to_dict(db, trade)


@router.post("/trade-ins/{trade_id}/cancel")
async def cancel(trade_id: int, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    trade = await _get(db, trade_id)
    try:
        await svc.cancel(db, trade)
    except svc.TradeInError as exc:
        _fail(exc)
    await log_action(db, "trade_in", trade.id, "cancel", actor=who)
    await db.commit()
    return await svc.to_dict(db, trade)


# --- exclusions (R2.8) --------------------------------------------------------

class ExclusionIn(BaseModel):
    game_id: str | None = None
    card_id: str | None = None
    reason: str = Field(..., min_length=2, max_length=200)


async def _exclusion_rows(db) -> list[dict]:
    rows = (await db.execute(select(BuylistExclusion).order_by(BuylistExclusion.id.desc()))).scalars().all()
    names = dict((await db.execute(select(Card.id, Card.name_en).where(Card.id.in_([r.card_id for r in rows if r.card_id]))))
                 .all()) if any(r.card_id for r in rows) else {}
    return [{"id": r.id, "game_id": r.game_id, "card_id": r.card_id, "card_name": names.get(r.card_id), "reason": r.reason}
            for r in rows]


@router.get("/buylist/exclusions")
async def list_exclusions(db: AsyncSession = Depends(get_db)):
    return await _exclusion_rows(db)


@router.post("/buylist/exclusions", status_code=201, dependencies=[Depends(require_owner)])
async def add_exclusion(body: ExclusionIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    if bool(body.game_id) == bool(body.card_id):
        raise HTTPException(422, "indica un juego o una carta")
    if body.card_id and await db.get(Card, body.card_id) is None:
        raise HTTPException(404, "Card not found")
    row = BuylistExclusion(game_id=body.game_id, card_id=body.card_id, reason=body.reason.strip())
    db.add(row)
    await db.flush()
    await log_action(db, "buylist_exclusion", row.id, "create", body.model_dump(), actor=who)
    await db.commit()
    return next(r for r in await _exclusion_rows(db) if r["id"] == row.id)


@router.delete("/buylist/exclusions/{exclusion_id}", status_code=204, dependencies=[Depends(require_owner)])
async def remove_exclusion(exclusion_id: int, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    row = await db.get(BuylistExclusion, exclusion_id)
    if row is None:
        raise HTTPException(404, "not found")
    await db.delete(row)
    await log_action(db, "buylist_exclusion", exclusion_id, "delete", actor=who)
    await db.commit()
