"""Returns (E1 R8.2, R8.3): take back some or all of a past sale's lines.

Each returned line refunds its share of what the customer actually paid for
that line (after line and ticket discounts), pro-rated by quantity with the
last unit taking the rounding remainder, so returning every unit refunds the
line total exactly. Tax is split the same way. Restocks tracked SKUs unless
the item is damaged. Cash refunds need an open shift. Caller commits.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.sale import Sale
from app.models.sku import SaleLine, SalePayment, SaleReturn, SaleReturnLine, Sku
from app.services import inventory, loyalty
from app.services import shifts as shift_svc
from app.settings_registry import get_setting

REFUND_METHODS = ("cash", "card", "transfer", "store_credit", "mercadopago")   # mercadopago: only a sale paid that way


class ReturnError(ValueError):
    pass


@dataclass
class ReturnLineRequest:
    sale_line_id: int
    quantity: int
    restock: bool = True


async def returned_quantities(db: AsyncSession, sale_id: int) -> dict[int, int]:
    rows = (await db.execute(select(SaleReturnLine.sale_line_id, func.sum(SaleReturnLine.quantity))
                             .join(SaleReturn, SaleReturn.id == SaleReturnLine.return_id)
                             .where(SaleReturn.sale_id == sale_id).group_by(SaleReturnLine.sale_line_id))).all()
    return dict(rows)


async def _returned_amounts(db, line_id: int) -> tuple[int, int, int]:
    row = (await db.execute(select(func.coalesce(func.sum(SaleReturnLine.total_cents), 0),
                                   func.coalesce(func.sum(SaleReturnLine.net_cents), 0),
                                   func.coalesce(func.sum(SaleReturnLine.tax_cents), 0))
                            .where(SaleReturnLine.sale_line_id == line_id))).one()
    return row[0], row[1], row[2]


def _share(amount: int, qty: int, of: int) -> int:
    return amount * qty // of


async def create_return(db: AsyncSession, sale: Sale, lines: list[ReturnLineRequest], refund_method: str,
                        reason: str | None, staff_id: int | None, is_owner: bool = False) -> SaleReturn:
    if sale.status != "completed":
        raise ReturnError("solo se pueden devolver ventas completadas")
    if refund_method not in REFUND_METHODS:
        raise ReturnError("método de reembolso no válido")
    if not lines:
        raise ReturnError("elige al menos un artículo")
    paid_mp = (await db.execute(select(SalePayment.id).where(SalePayment.sale_id == sale.id,
                                                             SalePayment.method == "mercadopago"))).first() is not None
    if refund_method == "mercadopago" and not (paid_mp and sale.order_id):
        raise ReturnError("esta venta no se pagó con Mercado Pago")
    if paid_mp and not is_owner:
        raise ReturnError("las devoluciones de ventas pagadas con Mercado Pago las aprueba el dueño")
    if await get_setting(db, "returns_damaged_only") and not is_owner and any(l.restock for l in lines):
        raise ReturnError("solo se aceptan devoluciones de producto dañado; márcalo como dañado o pide al dueño que la autorice")
    window = int(await get_setting(db, "return_window_days"))
    if sale.created_at and datetime.utcnow() - sale.created_at > timedelta(days=window) and not is_owner:
        raise ReturnError(f"la venta tiene más de {window} días; solo el dueño puede aceptar la devolución")
    shift = await shift_svc.current(db)
    if refund_method == "cash" and shift is None:
        raise ReturnError("abre la caja antes de reembolsar en efectivo")

    sale_lines = {ln.id: ln for ln in (await db.execute(select(SaleLine).where(SaleLine.sale_id == sale.id))).scalars()}
    already = await returned_quantities(db, sale.id)
    ret = SaleReturn(sale_id=sale.id, shift_id=shift.id if shift else None, staff_user_id=staff_id,
                     refund_method=refund_method, refund_cents=0, reason=reason)
    db.add(ret)
    await db.flush()
    seen: set[int] = set()
    total = 0
    refunded: list[tuple[SaleLine, int]] = []
    for req in lines:
        ln = sale_lines.get(req.sale_line_id)
        if ln is None:
            raise ReturnError("esa línea no es de esta venta")
        if req.sale_line_id in seen:
            raise ReturnError("cada línea solo una vez por devolución")
        seen.add(req.sale_line_id)
        left = ln.quantity - already.get(ln.id, 0)
        if req.quantity <= 0 or req.quantity > left:
            raise ReturnError(f"de «{ln.description}» se pueden devolver {left}")
        if req.quantity == left:
            # Last units refund whatever is left of the line, so rounding never leaks.
            paid_t, paid_n, paid_x = await _returned_amounts(db, ln.id)
            t, n, x = ln.total_cents - paid_t, ln.net_cents - paid_n, ln.tax_cents - paid_x
        else:
            t = _share(ln.total_cents, req.quantity, ln.quantity)
            n = _share(ln.net_cents, req.quantity, ln.quantity)
            x = t - n
        db.add(SaleReturnLine(return_id=ret.id, sale_line_id=ln.id, quantity=req.quantity,
                              restock=req.restock, total_cents=t, net_cents=n, tax_cents=x))
        total += t
        refunded.append((ln, t))
        if req.restock and ln.sku_id is not None:
            sku = await db.get(Sku, ln.sku_id)
            if sku is not None and sku.tracked:
                await inventory.restock(db, sku.id, req.quantity, "return", ref_type="sale_return", ref_id=ret.id,
                                        staff_user_id=staff_id)
    if refund_method == "cash" and total > await shift_svc.expected_cash(db, shift):
        raise ReturnError("no hay suficiente efectivo en la caja para este reembolso")
    ret.refund_cents = total
    from app.tournaments import fees
    await fees.mark_unpaid(db, [ln for ln, _ in refunded])   # E3 R3.4: a refunded entry is unpaid again
    try:
        await loyalty.settle_return(db, sale, ret.id, refund_method, total, refunded, staff_id)
    except loyalty.LoyaltyError as exc:
        raise ReturnError(str(exc)) from exc
    if refund_method == "mercadopago":           # last step: everything else is validated before money moves
        from app.payments import service as pay_svc
        try:
            await pay_svc.refund(db, sale.order_id, total, reason=f"devolución {sale.number}", staff_id=staff_id)
        except pay_svc.RefundError as exc:
            raise ReturnError(str(exc)) from exc
    await db.flush()
    return ret


async def return_dict(db: AsyncSession, ret: SaleReturn) -> dict:
    lines = (await db.execute(select(SaleReturnLine, SaleLine.description).join(SaleLine, SaleLine.id == SaleReturnLine.sale_line_id)
                              .where(SaleReturnLine.return_id == ret.id))).all()
    return {"id": ret.id, "sale_id": ret.sale_id, "shift_id": ret.shift_id, "refund_method": ret.refund_method,
            "refund_cents": ret.refund_cents, "reason": ret.reason,
            "created_at": ret.created_at.isoformat() if ret.created_at else None,
            "lines": [{"sale_line_id": r.sale_line_id, "description": d, "quantity": r.quantity, "restock": r.restock,
                       "total_cents": r.total_cents, "net_cents": r.net_cents, "tax_cents": r.tax_cents} for r, d in lines]}
