"""Store credit and points ledger (E2 R3). The only writer of `ledger_entry`
and of the cached balances on `customer`. Caller commits.

Balances change with one conditional UPDATE, so two cashiers spending the
same credit at once can't take it below zero: the second UPDATE matches no
row and raises InsufficientCredit. Entries are never edited; corrections and
reversals are new entries.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.customer import Customer, LedgerEntry

ACCOUNTS = {"credit": "credit_balance_cents", "points": "points_balance_cents"}
REASONS = {
    "credit": {"trade_in", "refund", "tournament_prize", "sale_payment", "void_reversal", "return", "adjustment", "migration"},
    "points": {"sale_earn", "cash_bonus", "redeem", "tournament_attendance", "birthday", "void_reversal", "return", "adjustment"},
}
NOT_ACTIVITY = {"adjustment", "migration"}


class LedgerError(ValueError):
    pass


class InsufficientCredit(LedgerError):
    pass


class InsufficientPoints(LedgerError):
    pass


async def post(db: AsyncSession, customer_id: int, account: str, delta_cents: int, reason: str, *,
               ref_type: str | None = None, ref_id: int | None = None, staff_id: int | None = None,
               note: str | None = None, allow_negative: bool = False, reverses: int | None = None) -> LedgerEntry:
    if account not in ACCOUNTS:
        raise LedgerError(f"cuenta inválida: {account}")
    if reason not in REASONS[account]:
        raise LedgerError(f"motivo inválido para {account}: {reason}")
    if delta_cents == 0:
        raise LedgerError("el movimiento no puede ser de 0")
    col = ACCOUNTS[account]
    # Credit never goes below zero. Points may (a return reversing points
    # already spent) only when the caller allows it.
    guard = "" if (account == "points" and allow_negative) else f" AND {col} + :d >= 0"
    activity = ", last_activity_at = :now" if reason not in NOT_ACTIVITY else ""
    now = datetime.utcnow()
    row = (await db.execute(text(
        f"UPDATE customer SET {col} = {col} + :d{activity} WHERE id = :id AND anonymized_at IS NULL{guard} RETURNING {col}"),
        {"d": delta_cents, "id": customer_id, "now": now})).first()
    if row is None:
        customer = await db.get(Customer, customer_id)
        if customer is None or customer.anonymized_at is not None:
            raise LedgerError("cliente no encontrado")
        if account == "credit":
            raise InsufficientCredit(f"el cliente solo tiene ${customer.credit_balance_cents / 100:,.2f} de crédito")
        raise InsufficientPoints(f"el cliente solo tiene {customer.points_balance_cents // 100} puntos")
    entry = LedgerEntry(customer_id=customer_id, account=account, delta_cents=delta_cents, balance_after_cents=row[0],
                        reason=reason, ref_type=ref_type, ref_id=ref_id, reverses_entry_id=reverses,
                        staff_user_id=staff_id, note=note, created_at=now)
    db.add(entry)
    await db.flush()
    customer = await db.get(Customer, customer_id)
    if customer is not None:
        await db.refresh(customer)
        if reason not in NOT_ACTIVITY and reason != "birthday" and customer.birthday_month:
            from app.services.loyalty import maybe_birthday
            await maybe_birthday(db, customer)
    return entry


async def reverse(db: AsyncSession, entry_id: int, *, reason: str = "void_reversal", staff_id: int | None = None,
                  note: str | None = None, fraction: tuple[int, int] | None = None) -> LedgerEntry | None:
    """Post the opposite of an entry (or `fraction` = (num, den) of it, rounded
    half-up). Reversing points may go negative; reversing a credit payment
    gives the credit back."""
    orig = await db.get(LedgerEntry, entry_id)
    if orig is None:
        raise LedgerError("movimiento no encontrado")
    amount = -orig.delta_cents
    if fraction:
        num, den = fraction
        sign = 1 if amount > 0 else -1
        amount = sign * ((2 * abs(amount) * num + den) // (2 * den))
    if amount == 0:
        return None
    return await post(db, orig.customer_id, orig.account, amount, reason, ref_type=orig.ref_type, ref_id=orig.ref_id,
                      staff_id=staff_id, note=note, reverses=orig.id, allow_negative=orig.account == "points")


async def entries_for(db: AsyncSession, ref_type: str, ref_id: int) -> list[LedgerEntry]:
    return (await db.execute(select(LedgerEntry).where(LedgerEntry.ref_type == ref_type, LedgerEntry.ref_id == ref_id)
                             .order_by(LedgerEntry.id))).scalars().all()


async def check_balances(db: AsyncSession, customer_id: int) -> None:
    """Assert cached balances equal the sum of entries (tests and the system page)."""
    sums = dict((await db.execute(text(
        "SELECT account, COALESCE(SUM(delta_cents), 0) FROM ledger_entry WHERE customer_id = :id GROUP BY account"),
        {"id": customer_id})).all())
    c = await db.get(Customer, customer_id)
    await db.refresh(c)
    if (c.credit_balance_cents, c.points_balance_cents) != (sums.get("credit", 0), sums.get("points", 0)):
        raise AssertionError(f"customer {customer_id}: cached {(c.credit_balance_cents, c.points_balance_cents)} != {sums}")
