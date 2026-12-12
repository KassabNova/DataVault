from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.card import Card
from app.models.scan import TradeIn, TradeInItem
from app.services.skus import add_single_stock
from app.services.pricing import calculate_store_prices

router = APIRouter(prefix="/api/v1", tags=["buylist"])


@router.get("/buylist/quote/{card_id}")
async def get_buy_quote(card_id: str, condition: str = "NM", db: AsyncSession = Depends(get_db)):
    """Get the store's buy price offer for a card."""
    card = (await db.execute(select(Card).where(Card.id == card_id))).scalar_one_or_none()
    if not card:
        raise HTTPException(404, "Card not found")

    prices = await calculate_store_prices(db, card_id, card.game_id, card.rarity)

    # Apply condition modifier to buy price
    condition_mults = {"NM": 1.0, "LP": 0.85, "MP": 0.70, "HP": 0.50, "DMG": 0.25}
    mult = condition_mults.get(condition, 1.0)
    buy_price = round(prices["buy_price"] * mult, 2) if prices["buy_price"] else None

    return {
        "card_id": card_id,
        "card_name": card.name_en,
        "condition": condition,
        "buy_price": buy_price,
        "currency": "MXN",
        "image_url": card.image_url_small,
    }


class TradeInItemCreate(BaseModel):
    card_id: str
    quantity: int = Field(ge=1, default=1)
    condition: str = "NM"
    language: str = "en"
    is_foil: bool = False
    offered_price_cents: int = Field(..., ge=0)


class TradeInCreate(BaseModel):
    items: list[TradeInItemCreate] = Field(min_length=1)
    payout_method: str = Field("cash", pattern="^(cash|credit)$")
    notes: str | None = None


@router.post("/trade-ins", status_code=201)
async def create_trade_in(body: TradeInCreate, db: AsyncSession = Depends(get_db)):
    """Record a trade-in and put the cards into stock as single SKUs, with the
    offer as unit cost. Store-credit payouts are posted by E2; cash payouts are
    recorded on the shift by E1 task 7."""
    trade = TradeIn(payout_method=body.payout_method, notes=body.notes,
                    total_payout_cents=sum(i.offered_price_cents * i.quantity for i in body.items))
    db.add(trade)
    await db.flush()
    for item in body.items:
        if await db.get(Card, item.card_id) is None:
            await db.rollback()
            raise HTTPException(404, f"card {item.card_id} not found")
        finish = "foil" if item.is_foil else "normal"
        sku = await add_single_stock(db, item.card_id, item.quantity, condition=item.condition,
                                     language=item.language, finish=finish, unit_cost_cents=item.offered_price_cents,
                                     ref_type="trade_in", ref_id=trade.id)
        db.add(TradeInItem(trade_in_id=trade.id, card_id=item.card_id, sku_id=sku.id, quantity=item.quantity,
                           condition=item.condition.upper(), language=item.language.lower(), finish=finish,
                           offered_price_cents=item.offered_price_cents))
    await db.commit()
    return {"id": trade.id, "total_payout_cents": trade.total_payout_cents, "payout_method": trade.payout_method,
            "items": len(body.items)}


@router.get("/trade-ins")
async def list_trade_ins(db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(TradeIn).order_by(TradeIn.id.desc()).limit(100))).scalars()
    return [{"id": t.id, "total_payout_cents": t.total_payout_cents, "payout_method": t.payout_method,
             "notes": t.notes, "created_at": t.created_at.isoformat() if t.created_at else None} for t in rows]
