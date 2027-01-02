"""POS sales (E1 R5, R6, R8.1): complete a ticket and void it.

complete_sale() recomputes every amount on the server with app.pos.tax, checks
the client's expected total to the cent, checks payments, and in ONE
transaction writes the sale, its lines and payments and takes the stock out
through the inventory service.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.sku import SaleLine, SalePayment, Shift, Sku, SkuCategory, TaxCategory
from app.models.sale import Sale
from app.pos.tax import LineInput, TaxError, compute_ticket, percent_of
from app.services import inventory, loyalty
from app.tournaments import fees

PAYMENT_METHODS = ("cash", "card", "transfer", "store_credit")
ONLINE_METHODS = ("mercadopago",)   # E19: only for an order already paid online (orders.pickup), never from the POS


class SaleError(ValueError):
    pass


class NoOpenShift(SaleError):
    pass


class TotalMismatch(SaleError):
    def __init__(self, expected: int, actual: int):
        super().__init__(f"the cart total ({expected}) doesn't match the server total ({actual}); reload the cart")
        self.expected, self.actual = expected, actual


@dataclass
class LineRequest:
    sku_id: int | None = None
    description: str | None = None
    category_id: str | None = None
    quantity: int = 1
    unit_shelf_cents: int | None = None  # override; default the SKU's shelf price
    line_discount_cents: int = 0
    line_discount_bp: int | None = None  # percent discount alternative (1000 = 10 %)
    tournament_player_id: int | None = None  # E3: entry fee line for this player
    location_id: int | None = None       # singles: the stack or binder the card was taken from (E5 R12)


@dataclass
class PaymentRequest:
    method: str
    amount_cents: int
    tendered_cents: int | None = None
    reference: str | None = None


async def _next_number(db: AsyncSession, now: datetime) -> str:
    year = f"{now:%Y}"
    last = (await db.execute(select(func.max(Sale.number)).where(Sale.number.like(f"{year}-%")))).scalar()
    seq = int(last.split("-")[1]) + 1 if last else 1
    return f"{year}-{seq:06d}"


async def complete_sale(db: AsyncSession, lines: list[LineRequest], payments: list[PaymentRequest], *,
                        ticket_discount_cents: int = 0, ticket_discount_bp: int | None = None,
                        expected_total_cents: int | None = None, notes: str | None = None,
                        staff_user_id: int | None = None, customer_id: int | None = None,
                        order_id: int | None = None, points_redeem_cents: int = 0, redeem_code: str | None = None,
                        online_paid: bool = False) -> Sale:
    """Caller commits on success and rolls back on error."""
    if not lines:
        raise SaleError("the ticket has no lines")
    taxes = {t.id: t for t in (await db.execute(select(TaxCategory))).scalars()}
    cats = {c.id: c for c in (await db.execute(select(SkuCategory))).scalars()}

    resolved = []  # (request, sku | None, unit_shelf, rate_bp, category_id, line_discount)
    for ln in lines:
        if ln.quantity <= 0:
            raise SaleError("quantity must be positive")
        if ln.sku_id is not None:
            sku = await db.get(Sku, ln.sku_id)
            if sku is None:
                raise SaleError(f"SKU {ln.sku_id} not found")
            if not sku.active:
                raise SaleError(f"{sku.name} is inactive")
            unit = ln.unit_shelf_cents if ln.unit_shelf_cents is not None else sku.shelf_price_cents
            if unit is None:
                raise SaleError(f"{sku.name} has no price; enter one")
            tax = taxes[sku.tax_category_id or cats[sku.category_id].default_tax_category_id]
            category_id = sku.category_id
        else:
            if not ln.description or ln.unit_shelf_cents is None or ln.category_id not in cats:
                raise SaleError("a custom line needs a description, a price and a valid category")
            sku, unit = None, ln.unit_shelf_cents
            tax = taxes[cats[ln.category_id].default_tax_category_id]
            category_id = ln.category_id
        if unit < 0:
            raise SaleError("prices can't be negative")
        discount = ln.line_discount_cents
        if ln.line_discount_bp is not None:
            discount = percent_of(unit * ln.quantity, ln.line_discount_bp)
        resolved.append((ln, sku, unit, tax.rate_bp, category_id, discount))

    try:
        gross_after_line = sum(u * r.quantity - d for r, _, u, _, _, d in resolved)
        ticket_discount = percent_of(gross_after_line, ticket_discount_bp) if ticket_discount_bp is not None \
            else ticket_discount_cents
        inputs = [LineInput(u, r.quantity, rate, d) for r, _, u, rate, _, d in resolved]
        before_points = compute_ticket(inputs, ticket_discount).total_cents
        # Points are a discount on the ticket (R6.1), so tax is computed on the reduced amount.
        customer = await loyalty.customer_for_sale(db, customer_id)
        await loyalty.check_redeem(db, customer, points_redeem_cents, before_points, redeem_code)
        ticket = compute_ticket(inputs, ticket_discount + points_redeem_cents)
    except TaxError as exc:
        raise SaleError(str(exc)) from exc
    except loyalty.LoyaltyError as exc:
        raise SaleError(str(exc)) from exc
    if expected_total_cents is not None and expected_total_cents != ticket.total_cents:
        raise TotalMismatch(expected_total_cents, ticket.total_cents)

    entries = [(req.tournament_player_id, sku, req.quantity) for (req, sku, *_r) in resolved if req.tournament_player_id]
    if entries:
        try:
            await fees.check_lines(db, entries)
        except fees.FeeError as exc:
            raise SaleError(str(exc)) from exc
    if not payments:
        raise SaleError("add a payment")
    change = 0
    for p in payments:
        if p.method not in PAYMENT_METHODS and not (online_paid and p.method in ONLINE_METHODS):
            raise SaleError(f"unknown payment method {p.method}")
        if p.amount_cents <= 0:
            raise SaleError("payment amounts must be positive")
        if p.method == "cash" and p.tendered_cents is not None:
            if p.tendered_cents < p.amount_cents:
                raise SaleError("cash tendered is less than the cash amount")
            change += p.tendered_cents - p.amount_cents
        elif p.tendered_cents is not None:
            raise SaleError("only cash payments have a tendered amount")
        if p.method == "store_credit" and customer is None:
            raise SaleError("para pagar con crédito de tienda elige al cliente")
    paid = sum(p.amount_cents for p in payments)
    if paid != ticket.total_cents:
        raise SaleError(f"payments ({paid}) must equal the total ({ticket.total_cents})")

    now = datetime.utcnow()
    shift = (await db.execute(select(Shift).where(Shift.status == "open"))).scalar_one_or_none()
    if shift is None and any(p.method == "cash" for p in payments):
        raise NoOpenShift("abre la caja antes de cobrar en efectivo")
    sale = Sale(number=await _next_number(db, now), status="completed", shift_id=shift.id if shift else None,
                staff_user_id=staff_user_id, customer_id=customer_id, order_id=order_id,
                subtotal_cents=ticket.subtotal_cents, discount_cents=ticket.discount_cents,
                net_cents=ticket.net_cents, tax_cents=ticket.tax_cents, total_cents=ticket.total_cents,
                change_cents=change, notes=notes, created_at=now)
    db.add(sale)
    await db.flush()
    sale_lines = []
    for seq, ((req, sku, unit, rate, category_id, _), res) in enumerate(zip(resolved, ticket.lines)):
        sale_lines.append(SaleLine(
            sale_id=sale.id, seq=seq, sku_id=sku.id if sku else None,
            description=sku.name if sku else req.description, category_id=category_id,
            game_id=sku.game_id if sku else None, quantity=req.quantity, unit_shelf_cents=unit,
            line_discount_cents=res.line_discount_cents, ticket_discount_cents=res.ticket_discount_cents,
            total_cents=res.total_cents, tax_rate_bp=rate, net_cents=res.net_cents, tax_cents=res.tax_cents,
            unit_cost_cents=sku.cost_cents if sku else None, card_id=sku.card_id if sku else None,
            condition=sku.condition if sku else None, finish=sku.finish if sku else None,
            tournament_player_id=req.tournament_player_id))
        db.add(sale_lines[-1])
        if sku is not None and sku.tracked:
            if order_id is not None:
                await inventory.pickup(db, sku.id, req.quantity, ref_type="sale", ref_id=sale.id, staff_user_id=staff_user_id)
            else:
                await inventory.sell(db, sku.id, req.quantity, ref_type="sale", ref_id=sale.id, staff_user_id=staff_user_id,
                                     location_id=req.location_id)
    if any(ln.tournament_player_id for ln in sale_lines):
        await db.flush()
        await fees.mark_paid(db, sale_lines)
    for p in payments:
        db.add(SalePayment(sale_id=sale.id, method=p.method, amount_cents=p.amount_cents,
                           tendered_cents=p.tendered_cents, reference=p.reference))
    await db.flush()
    try:
        await loyalty.settle_sale(db, sale, customer, sale_lines,
                                  credit_paid=sum(p.amount_cents for p in payments if p.method == "store_credit"),
                                  cash_kept=sum(p.amount_cents for p in payments if p.method == "cash"),
                                  redeemed=points_redeem_cents, staff_id=staff_user_id)
    except loyalty.LoyaltyError as exc:
        raise SaleError(str(exc)) from exc
    await db.flush()
    return sale


async def void_sale(db: AsyncSession, sale: Sale, reason: str | None, staff_user_id: int | None = None,
                    is_owner: bool = True) -> Sale:
    """Full void: stock back for tracked lines, sale marked voided. The owner may
    void any sale; other staff only sales of the shift still open (R8.1). A sale
    with returns can't be voided. Caller commits."""
    if sale.status == "voided":
        raise SaleError("sale already voided")
    if not is_owner:
        shift = (await db.execute(select(Shift).where(Shift.status == "open"))).scalar_one_or_none()
        if shift is None or sale.shift_id != shift.id:
            raise SaleError("solo el dueño puede anular ventas de otro turno; usa una devolución")
    from app.models.sku import SaleReturn
    if (await db.execute(select(SalePayment.id).where(SalePayment.sale_id == sale.id, SalePayment.method.in_(ONLINE_METHODS)))).first():
        raise SaleError("esta venta se pagó con Mercado Pago; usa una devolución para reembolsar")
    if (await db.execute(select(SaleReturn.id).where(SaleReturn.sale_id == sale.id))).first():
        raise SaleError("esta venta ya tiene devoluciones; no se puede anular")
    lines = (await db.execute(select(SaleLine).where(SaleLine.sale_id == sale.id))).scalars().all()
    for ln in lines:
        if ln.sku_id is None:
            continue
        sku = await db.get(Sku, ln.sku_id)
        if sku is not None and sku.tracked:
            await inventory.restock(db, sku.id, ln.quantity, "void", ref_type="sale", ref_id=sale.id,
                                    staff_user_id=staff_user_id)
    await loyalty.void_sale(db, sale, staff_user_id)
    await fees.mark_unpaid(db, lines)
    sale.status = "voided"
    sale.voided_at = datetime.utcnow()
    sale.voided_by = staff_user_id
    sale.void_reason = reason
    await db.flush()
    return sale
