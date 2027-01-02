"""Trade-ins (E6 R2): drafts saved as staff price the pile, then accept in one
transaction. Caller commits on success and rolls back on error.

Accepting: pay the seller (cash out of the open shift, or a bank transfer),
receive every line into its single SKU with the unit cost the store paid, and
mark the trade-in accepted. When staff change the final total, unit costs are
scaled to it so margins match what was really paid. Store credit (E2 task 5)
posts a `trade_in` credit entry to the customer; its unit costs use the cash
equivalent (credit ÷ bonus), so the bonus doesn't inflate the cost. «Buscamos» cards at full market
(E14) get no credit bonus.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.buylist import offers
from app.models.card import Card
from app.models.scan import TradeIn, TradeInItem
from app.services import ledger, shifts
from app.services.skus import add_single_stock, price_suggestion
from app.settings_registry import get_setting

PAYOUTS = ("cash", "transfer", "credit")
from app.services.skus import FINISHES  # every finish we price: reverse holo, cold foil, 1st edition…  # noqa: E402


class TradeInError(ValueError):
    pass


@dataclass
class LineIn:
    card_id: str
    quantity: int = 1
    condition: str = "NM"
    language: str = "en"
    finish: str = "normal"
    offer_cents: int | None = None  # per unit; None = the suggested offer


async def _lines(db, trade_id: int) -> list[TradeInItem]:
    return (await db.execute(select(TradeInItem).where(TradeInItem.trade_in_id == trade_id)
                             .order_by(TradeInItem.seq))).scalars().all()


async def _refresh_totals(db, trade: TradeIn) -> None:
    lines = await _lines(db, trade.id)
    trade.cash_offer_cents = sum(l.offered_price_cents * l.quantity for l in lines)
    pcts: dict[str, int] = {}
    for l in lines:
        if l.card_id not in pcts:
            pcts[l.card_id] = await offers.credit_pct(db, l.card_id)
    trade.credit_offer_cents = sum(offers.credit_total(l.offered_price_cents * l.quantity, pcts[l.card_id]) for l in lines)
    trade.updated_at = datetime.utcnow()


def _editable(trade: TradeIn) -> None:
    if trade.status != "draft":
        raise TradeInError(f"la compra #{trade.id} ya está {'aceptada' if trade.status == 'accepted' else 'cancelada'}")


async def create_draft(db: AsyncSession, staff_id: int | None) -> TradeIn:
    trade = TradeIn(status="draft", payout_method="cash", staff_user_id=staff_id, updated_at=datetime.utcnow())
    db.add(trade)
    await db.flush()
    return trade


async def update_draft(db: AsyncSession, trade: TradeIn, lines: list[LineIn] | None = None, *,
                       seller_name: str | None = None, notes: str | None = None,
                       customer_id: int | None = None, fields: set[str] = frozenset()) -> TradeIn:
    """Replace the lines (re-quoting each one) and/or header fields."""
    _editable(trade)
    if "seller_name" in fields:
        trade.seller_name = (seller_name or "").strip() or None
    if "notes" in fields:
        trade.notes = (notes or "").strip() or None
    if "customer_id" in fields:
        if customer_id is not None:
            from app.models.customer import Customer
            c = await db.get(Customer, customer_id)
            if c is None or c.anonymized_at is not None:
                raise TradeInError("cliente no encontrado")
            trade.seller_name = trade.seller_name or c.name
        trade.customer_id = customer_id
    if lines is not None:
        await db.execute(delete(TradeInItem).where(TradeInItem.trade_in_id == trade.id))
        for seq, ln in enumerate(lines):
            if ln.quantity < 1:
                raise TradeInError("la cantidad debe ser al menos 1")
            if ln.finish not in FINISHES:
                raise TradeInError(f"acabado inválido: {ln.finish}")
            if ln.offer_cents is not None and ln.offer_cents < 0:
                raise TradeInError("la oferta no puede ser negativa")
            try:
                q = await offers.quote(db, ln.card_id, ln.condition, ln.language, ln.finish)
            except LookupError as exc:
                raise TradeInError(str(exc)) from exc
            except ValueError as exc:
                raise TradeInError(str(exc)) from exc
            agreed = ln.offer_cents if ln.offer_cents is not None else q.suggested_cents
            flag_at = int(await get_setting(db, "buylist_flag_cents"))
            db.add(TradeInItem(trade_in_id=trade.id, seq=seq, card_id=ln.card_id, quantity=ln.quantity,
                               condition=ln.condition.upper(), language=ln.language.lower(), finish=ln.finish,
                               market_cents=q.market_cents, suggested_cents=q.suggested_cents,
                               offered_price_cents=agreed, excluded_reason=q.excluded_reason,
                               flagged=flag_at > 0 and agreed >= flag_at))
        await db.flush()
    await _refresh_totals(db, trade)
    await db.flush()
    return trade


def scaled_costs(lines: list[tuple[int, int]], total: int) -> list[int]:
    """Pure: per-unit costs for (unit_offer, quantity) lines so that
    Σ cost × qty is as close to `total` as whole cents allow (never above it)."""
    base = sum(u * q for u, q in lines)
    if base == 0:
        return [0 for _ in lines]
    return [u * total // base for u, _ in lines]


async def accept(db: AsyncSession, trade: TradeIn, payout_method: str, staff_id: int | None, *,
                 total_cents: int | None = None, reference: str | None = None,
                 flags_checked: bool = False) -> TradeIn:
    _editable(trade)
    lines = await _lines(db, trade.id)
    if not lines:
        raise TradeInError("la compra no tiene cartas")
    if payout_method not in PAYOUTS:
        raise TradeInError(f"forma de pago inválida: {payout_method}")
    if payout_method == "credit" and trade.customer_id is None:
        raise TradeInError("elige al cliente para darle crédito de tienda")
    if any(l.flagged for l in lines) and not flags_checked:
        raise TradeInError("hay cartas marcadas para revisar; confirma que revisaste autenticidad y condición")
    await _refresh_totals(db, trade)
    default = trade.credit_offer_cents if payout_method == "credit" else trade.cash_offer_cents
    total = default if total_cents is None else total_cents
    if total < 0:
        raise TradeInError("el total no puede ser negativo")
    if total == 0:
        raise TradeInError("el total es $0; quita las cartas que no compras o cancela la compra")

    if payout_method == "cash":
        if await shifts.current(db) is None:
            raise TradeInError("abre la caja para pagar en efectivo")
        try:
            mv = await shifts.add_movement(db, -total, f"Compra de cartas #{trade.id}", staff_id)
        except shifts.ShiftError as exc:
            raise TradeInError(str(exc)) from exc
        trade.cash_movement_id, trade.shift_id = mv.id, mv.shift_id
    else:
        current = await shifts.current(db)
        trade.shift_id = current.id if current else None
    if payout_method == "credit":
        try:
            await ledger.post(db, trade.customer_id, "credit", total, "trade_in", ref_type="trade_in", ref_id=trade.id,
                              staff_id=staff_id, note=f"Compra de cartas #{trade.id}")
        except ledger.LedgerError as exc:
            raise TradeInError(str(exc)) from exc
        # cost at the cash equivalent (credit ÷ its bonus); lines at full market have no bonus
        cost_total = total * trade.cash_offer_cents // trade.credit_offer_cents if trade.credit_offer_cents else total
    else:
        cost_total = total

    costs = scaled_costs([(l.offered_price_cents, l.quantity) for l in lines], cost_total)
    for line, cost in zip(lines, costs):
        if await db.get(Card, line.card_id) is None:
            raise TradeInError(f"la carta {line.card_id} ya no existe en el catálogo")
        sku = await add_single_stock(db, line.card_id, line.quantity, condition=line.condition,
                                     language=line.language, finish=line.finish, unit_cost_cents=cost,
                                     reason="trade_in", ref_type="trade_in", ref_id=trade.id)
        if sku.shelf_price_cents is None:  # a new SKU starts at the suggested shelf price
            sug = await price_suggestion(db, sku)
            if sug["available"]:
                sku.shelf_price_cents = sug["shelf_price_cents"]
        line.sku_id = sku.id
    trade.status, trade.payout_method, trade.total_payout_cents = "accepted", payout_method, total
    trade.payout_reference = (reference or "").strip() or None
    trade.accepted_at, trade.accepted_by = datetime.utcnow(), staff_id
    await db.flush()
    from app.buylist import online
    await online.trade_closed(db, trade, accepted=True)      # E14: closes the online quote it came from
    return trade


async def cancel(db: AsyncSession, trade: TradeIn) -> TradeIn:
    _editable(trade)
    trade.status, trade.updated_at = "cancelled", datetime.utcnow()
    await db.flush()
    from app.buylist import online
    await online.trade_closed(db, trade, accepted=False)     # E14: the quote goes back to «enviada» while valid
    return trade


async def _customer(db, customer_id: int | None) -> dict | None:
    if customer_id is None:
        return None
    from app.models.customer import Customer
    from app.services.customers import to_dict as cdict
    c = await db.get(Customer, customer_id)
    return cdict(c) if c else None


async def to_dict(db: AsyncSession, trade: TradeIn) -> dict:
    from app.models.account import StaffUser
    lines = await _lines(db, trade.id)
    cards = {c.id: c for c in (await db.execute(select(Card).where(Card.id.in_([l.card_id for l in lines])))).scalars()}
    staff = await db.get(StaffUser, trade.accepted_by or trade.staff_user_id) if (trade.accepted_by or trade.staff_user_id) else None
    iso = lambda d: d.isoformat() if d else None  # noqa: E731
    return {
        "id": trade.id, "status": trade.status, "seller_name": trade.seller_name, "customer_id": trade.customer_id,
        "customer": await _customer(db, trade.customer_id),
        "notes": trade.notes, "payout_method": trade.payout_method, "payout_reference": trade.payout_reference,
        "cash_offer_cents": trade.cash_offer_cents, "credit_offer_cents": trade.credit_offer_cents,
        "total_payout_cents": trade.total_payout_cents, "shift_id": trade.shift_id, "staff_name": staff.name if staff else None,
        "created_at": iso(trade.created_at), "updated_at": iso(trade.updated_at), "accepted_at": iso(trade.accepted_at),
        "quote_id": trade.quote_id,
        "flagged_count": sum(1 for l in lines if l.flagged), "units": sum(l.quantity for l in lines),
        "lines": [{
            "seq": l.seq, "card_id": l.card_id, "name": cards[l.card_id].name_en if l.card_id in cards else l.card_id,
            "set_id": cards[l.card_id].set_id if l.card_id in cards else None,
            "collector_number": cards[l.card_id].collector_number if l.card_id in cards else None,
            "rarity": cards[l.card_id].rarity if l.card_id in cards else None,
            "image_url": cards[l.card_id].img_small if l.card_id in cards else None,
            "quantity": l.quantity, "condition": l.condition, "language": l.language, "finish": l.finish,
            "market_cents": l.market_cents, "suggested_cents": l.suggested_cents, "offer_cents": l.offered_price_cents,
            "edited": l.offered_price_cents != l.suggested_cents, "flagged": l.flagged,
            "excluded_reason": l.excluded_reason, "sku_id": l.sku_id,
        } for l in lines],
    }
