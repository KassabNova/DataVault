"""Cash drawer shifts (E1 R9): one drawer for the store, one open shift at a time.

Expected cash = opening float + cash taken in sales (amount applied, not
tendered) − cash refunded in returns + cash movements (in > 0, out < 0).
Voided sales don't count. Caller commits.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.sale import Sale
from app.models.sku import CashMovement, SaleLine, SalePayment, SaleReturn, Shift


class ShiftError(ValueError):
    pass


async def current(db: AsyncSession) -> Shift | None:
    return (await db.execute(select(Shift).where(Shift.status == "open"))).scalar_one_or_none()


async def open_shift(db: AsyncSession, opening_cash_cents: int, staff_id: int | None, notes: str | None = None) -> Shift:
    if opening_cash_cents < 0:
        raise ShiftError("el fondo de caja no puede ser negativo")
    if await current(db) is not None:
        raise ShiftError("ya hay una caja abierta; ciérrala antes de abrir otra")
    shift = Shift(status="open", opened_by=staff_id, opening_cash_cents=opening_cash_cents, notes=notes,
                  opened_at=datetime.utcnow())
    db.add(shift)
    await db.flush()
    return shift


async def add_movement(db: AsyncSession, amount_cents: int, reason: str, staff_id: int | None) -> CashMovement:
    shift = await current(db)
    if shift is None:
        raise ShiftError("no hay caja abierta")
    if amount_cents == 0 or not reason.strip():
        raise ShiftError("indica un monto distinto de cero y el motivo")
    if amount_cents < 0 and -amount_cents > await expected_cash(db, shift):
        raise ShiftError("no hay tanto efectivo en la caja")
    mv = CashMovement(shift_id=shift.id, amount_cents=amount_cents, reason=reason.strip(), staff_user_id=staff_id)
    db.add(mv)
    await db.flush()
    return mv


async def _cash_in(db, shift_id: int) -> int:
    return (await db.execute(select(func.coalesce(func.sum(SalePayment.amount_cents), 0))
                             .join(Sale, Sale.id == SalePayment.sale_id)
                             .where(Sale.shift_id == shift_id, Sale.status == "completed",
                                    SalePayment.method == "cash"))).scalar_one()


async def _cash_refunded(db, shift_id: int) -> int:
    return (await db.execute(select(func.coalesce(func.sum(SaleReturn.refund_cents), 0))
                             .where(SaleReturn.shift_id == shift_id, SaleReturn.refund_method == "cash"))).scalar_one()


async def _movements(db, shift_id: int) -> int:
    return (await db.execute(select(func.coalesce(func.sum(CashMovement.amount_cents), 0))
                             .where(CashMovement.shift_id == shift_id))).scalar_one()


async def expected_cash(db: AsyncSession, shift: Shift) -> int:
    return (shift.opening_cash_cents + await _cash_in(db, shift.id) - await _cash_refunded(db, shift.id)
            + await _movements(db, shift.id))


async def close_shift(db: AsyncSession, counted_cash_cents: int, staff_id: int | None, notes: str | None = None) -> Shift:
    shift = await current(db)
    if shift is None:
        raise ShiftError("no hay caja abierta")
    if counted_cash_cents < 0:
        raise ShiftError("el efectivo contado no puede ser negativo")
    expected = await expected_cash(db, shift)
    shift.status = "closed"
    shift.closed_at = datetime.utcnow()
    shift.closed_by = staff_id
    shift.counted_cash_cents = counted_cash_cents
    shift.expected_cash_cents = expected
    shift.difference_cents = counted_cash_cents - expected
    if notes:
        shift.notes = f"{shift.notes}\n{notes}" if shift.notes else notes
    await db.flush()
    return shift


async def staff_names(db: AsyncSession, ids: set[int]) -> dict[int, str]:
    from app.models.account import StaffUser
    if not ids:
        return {}
    return dict((await db.execute(select(StaffUser.id, StaffUser.name).where(StaffUser.id.in_(ids)))).all())


async def sales_totals(db: AsyncSession, shift_ids: list[int]) -> dict[int, tuple[int, int]]:
    """shift id -> (completed sales, their total) for the shift list."""
    if not shift_ids:
        return {}
    rows = (await db.execute(select(Sale.shift_id, func.count(), func.coalesce(func.sum(Sale.total_cents), 0))
                             .where(Sale.shift_id.in_(shift_ids), Sale.status == "completed")
                             .group_by(Sale.shift_id))).all()
    return {sid: (n, t) for sid, n, t in rows}


async def report(db: AsyncSession, shift: Shift) -> dict:
    done = select(Sale.id).where(Sale.shift_id == shift.id, Sale.status == "completed")
    by_method = dict((await db.execute(select(SalePayment.method, func.sum(SalePayment.amount_cents))
                                       .where(SalePayment.sale_id.in_(done)).group_by(SalePayment.method))).all())
    by_category = dict((await db.execute(select(SaleLine.category_id, func.sum(SaleLine.total_cents))
                                         .where(SaleLine.sale_id.in_(done)).group_by(SaleLine.category_id))).all())
    counts = (await db.execute(select(func.count(), func.coalesce(func.sum(Sale.total_cents), 0), func.coalesce(func.sum(Sale.tax_cents), 0))
                               .where(Sale.id.in_(done)))).one()
    voided = (await db.execute(select(func.count()).where(Sale.shift_id == shift.id, Sale.status == "voided"))).scalar_one()
    returns = (await db.execute(select(SaleReturn.refund_method, func.count(), func.sum(SaleReturn.refund_cents))
                                .where(SaleReturn.shift_id == shift.id).group_by(SaleReturn.refund_method))).all()
    movements = (await db.execute(select(CashMovement).where(CashMovement.shift_id == shift.id)
                                  .order_by(CashMovement.id))).scalars().all()
    expected = shift.expected_cash_cents if shift.status == "closed" else await expected_cash(db, shift)
    names = await staff_names(db, {i for i in (shift.opened_by, shift.closed_by, *(m.staff_user_id for m in movements)) if i})
    return {
        "id": shift.id, "status": shift.status,
        "opened_at": shift.opened_at.isoformat() if shift.opened_at else None, "opened_by": shift.opened_by,
        "closed_at": shift.closed_at.isoformat() if shift.closed_at else None, "closed_by": shift.closed_by,
        "opening_cash_cents": shift.opening_cash_cents, "expected_cash_cents": expected,
        "counted_cash_cents": shift.counted_cash_cents, "difference_cents": shift.difference_cents,
        "sales_count": counts[0], "sales_total_cents": counts[1], "tax_cents": counts[2], "voided_count": voided,
        "by_method_cents": by_method, "by_category_cents": by_category,
        "refunds": [{"method": m, "count": n, "total_cents": t} for m, n, t in returns],
        "cash": {"sales_cents": await _cash_in(db, shift.id), "refunds_cents": await _cash_refunded(db, shift.id),
                 "movements_cents": await _movements(db, shift.id)},
        "movements": [{"id": m.id, "amount_cents": m.amount_cents, "reason": m.reason, "staff_user_id": m.staff_user_id,
                       "staff_name": names.get(m.staff_user_id),
                       "created_at": m.created_at.isoformat() if m.created_at else None} for m in movements],
        "notes": shift.notes,
        "opened_by_name": names.get(shift.opened_by), "closed_by_name": names.get(shift.closed_by),
    }
