"""Loyalty at the POS (E2 R4.5, R5, R6, R7). Called by the sales and returns
services inside their transaction; posts ledger entries with ref sale/return.

- Store-credit payments post a negative `sale_payment` credit entry.
- Points redemption is a ticket discount (the sales service applies it before
  tax); here it posts the negative `redeem` points entry.
- Earned points are computed per line (category rate on the part not paid
  with credit, plus each line's share of the cash bonus, scaled to the cap)
  and stored on each sale line so returns can take back exactly that line's.
"""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.loyalty import points as pts
from app.models.customer import Customer
from app.models.sale import Sale
from app.models.sku import SaleLine
from app.pos.tax import spread
from app.services import ledger
from app.settings_registry import get_setting

CODE_TTL = timedelta(minutes=10)
_codes: dict[int, tuple[str, datetime]] = {}  # customer id -> (code, expires); one API process (DEPLOYMENT.md)


class LoyaltyError(ValueError):
    pass


async def rules(db: AsyncSession) -> dict:
    g = lambda k: get_setting(db, k)  # noqa: E731
    return {"cash_bonus_bp": int(await g("points_cash_bonus_bp")), "cap_cents": int(await g("points_cap_per_ticket")) * 100,
            "redeem_step": int(await g("points_redeem_step")), "redeem_max_pct": int(await g("points_redeem_max_pct")),
            "confirm_above_cents": int(await g("points_redeem_confirm_above")) * 100}


async def rate_bp(db: AsyncSession, category_id: str) -> int:
    try:
        return int(await get_setting(db, f"points_rate_bp.{category_id}"))
    except KeyError:
        return 0


async def customer_for_sale(db: AsyncSession, customer_id: int | None) -> Customer | None:
    if customer_id is None:
        return None
    c = await db.get(Customer, customer_id)
    if c is None or c.anonymized_at is not None or not c.is_active:
        raise LoyaltyError("cliente no encontrado")
    return c


# ---- one-time redemption code (R6.4) ------------------------------------------

async def send_code(db: AsyncSession, c: Customer) -> None:
    from app import email
    code = f"{secrets.randbelow(10**6):06d}"
    _codes[c.id] = (code, datetime.utcnow() + CODE_TTL)
    await email.send(db, c.email, "redeem_code", c.locale or "es", name=c.name, url="", code=code)


def check_code(customer_id: int, code: str | None) -> None:
    saved = _codes.get(customer_id)
    if not code or saved is None or saved[1] < datetime.utcnow() or not secrets.compare_digest(saved[0], code.strip()):
        raise LoyaltyError("el código no es válido o ya venció; pide uno nuevo")
    _codes.pop(customer_id, None)


async def check_redeem(db: AsyncSession, c: Customer | None, amount: int, ticket_total: int, code: str | None) -> None:
    if amount == 0:
        return
    if c is None:
        raise LoyaltyError("para canjear puntos elige al cliente")
    r = await rules(db)
    try:
        pts.check_redeem(amount, ticket_total, c.points_balance_cents, r["redeem_step"], r["redeem_max_pct"])
    except pts.PointsError as exc:
        raise LoyaltyError(str(exc)) from exc
    if amount > r["confirm_above_cents"]:
        check_code(c.id, code)


# ---- after the sale is written ------------------------------------------------

async def settle_sale(db: AsyncSession, sale: Sale, c: Customer | None, lines: list[SaleLine], *, credit_paid: int,
                      cash_kept: int, redeemed: int, staff_id: int | None) -> None:
    if c is None:
        if credit_paid:
            raise LoyaltyError("para pagar con crédito de tienda elige al cliente")
        return
    ref = {"ref_type": "sale", "ref_id": sale.id, "staff_id": staff_id}
    try:
        if credit_paid:
            await ledger.post(db, c.id, "credit", -credit_paid, "sale_payment", note=f"Venta {sale.number}", **ref)
        if redeemed:
            await ledger.post(db, c.id, "points", -redeemed, "redeem", note=f"Venta {sale.number}", **ref)
    except ledger.LedgerError as exc:
        raise LoyaltyError(str(exc)) from exc
    r = await rules(db)
    totals = [ln.total_cents for ln in lines]
    rates = [await rate_bp(db, ln.category_id) for ln in lines]
    e = pts.earn(totals, rates, credit_paid, cash_kept, r["cash_bonus_bp"], r["cap_cents"])
    bonus = spread(e.cash_bonus, totals) if sum(totals) else [0] * len(lines)
    raw = [a + b for a, b in zip(e.lines, bonus)]
    per_line = raw if sum(raw) == e.total else (spread(e.total, raw) if sum(raw) else raw)
    for ln, p in zip(lines, per_line):
        ln.points_earned_cents = p
    earned_rate = min(sum(e.lines), e.total)
    if earned_rate:
        await ledger.post(db, c.id, "points", earned_rate, "sale_earn", note=f"Venta {sale.number}", **ref)
    if e.total - earned_rate:
        await ledger.post(db, c.id, "points", e.total - earned_rate, "cash_bonus", note=f"Venta {sale.number}", **ref)
    sale.points_earned_cents, sale.points_redeemed_cents = e.total, redeemed
    if not (credit_paid or redeemed or e.total):  # still activity for re-engagement
        c.last_activity_at = datetime.utcnow()
        await maybe_birthday(db, c)


async def void_sale(db: AsyncSession, sale: Sale, staff_id: int | None) -> None:
    """Reverse every entry the sale created that isn't reversed yet (R7.1)."""
    entries = await ledger.entries_for(db, "sale", sale.id)
    reversed_ids = {e.reverses_entry_id for e in entries if e.reverses_entry_id}
    # Sales with returns can't be voided (services.sales.void_sale), so return entries never need undoing here.
    for e in entries:
        if e.reverses_entry_id is None and e.id not in reversed_ids:
            await ledger.reverse(db, e.id, staff_id=staff_id, note=f"Anulación {sale.number}")


async def settle_return(db: AsyncSession, sale: Sale, ret_id: int, refund_method: str, refund_cents: int,
                        returned: list[tuple[SaleLine, int]], staff_id: int | None) -> dict:
    """R7.2: take back points earned on the returned lines, give back the
    returned share of redeemed points, and refund to store credit when that's
    the method. `returned` is (sale line, refunded cents of that line)."""
    if sale.customer_id is None:
        if refund_method == "store_credit":
            raise LoyaltyError("la venta no tiene cliente; reembolsa por otro medio")
        return {}
    ref = {"ref_type": "sale_return", "ref_id": ret_id, "staff_id": staff_id, "note": f"Devolución de {sale.number}"}
    took = sum(pts.reverse_fraction(ln.points_earned_cents, cents, ln.total_cents) for ln, cents in returned)
    back = (2 * sale.points_redeemed_cents * refund_cents + sale.total_cents) // (2 * sale.total_cents) if sale.total_cents else 0
    if took:
        await ledger.post(db, sale.customer_id, "points", -took, "return", allow_negative=True, **ref)
    if back:
        await ledger.post(db, sale.customer_id, "points", back, "return", **ref)
    if refund_method == "store_credit" and refund_cents:
        await ledger.post(db, sale.customer_id, "credit", refund_cents, "refund", **ref)
    return {"points_taken_cents": took, "points_back_cents": back}


# ---- other awards (R5.6, R5.7, R4.3) -----------------------------------------

async def maybe_birthday(db: AsyncSession, c: Customer) -> None:
    """Birthday points once a year, at the first activity in the birthday month."""
    from app.store_time import today
    d = today()
    if c.birthday_month != d.month or c.last_birthday_award_year == d.year or c.anonymized_at is not None:
        return
    amount = int(await get_setting(db, "points_birthday")) * 100
    c.last_birthday_award_year = d.year
    if amount > 0:
        await ledger.post(db, c.id, "points", amount, "birthday", ref_type="birthday", ref_id=d.year,
                          note=f"Cumpleaños {d.year}")


async def tournament_attendance(db: AsyncSession, c: Customer, tournament_id: int, staff_id: int | None) -> int:
    """Flat points for attending (E3 calls this). Once per tournament per customer."""
    from sqlalchemy import select
    from app.models.customer import LedgerEntry
    done = (await db.execute(select(LedgerEntry.id).where(
        LedgerEntry.customer_id == c.id, LedgerEntry.reason == "tournament_attendance",
        LedgerEntry.ref_type == "tournament", LedgerEntry.ref_id == tournament_id))).first()
    if done:
        return 0
    amount = int(await get_setting(db, "points_tournament_attendance")) * 100
    if amount:
        await ledger.post(db, c.id, "points", amount, "tournament_attendance", ref_type="tournament",
                          ref_id=tournament_id, staff_id=staff_id)
    return amount
