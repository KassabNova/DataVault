"""Customer profiles (E2 R1, R2, R11.2). Caller commits."""
from __future__ import annotations

import re
import secrets
from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.customer import Customer
from app.services.accounts import AccountError

CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"  # no 0/O/1/I/L
CODE_LEN = 5


class CustomerError(AccountError):
    pass


def norm_phone(value: str | None) -> str | None:
    """Digits only, Mexican +52 / 52 / 044 / 045 prefixes removed: '33 1234 5678'."""
    if not value:
        return None
    digits = re.sub(r"\D", "", value)
    if len(digits) == 12 and digits.startswith("52"):
        digits = digits[2:]
    elif len(digits) == 13 and digits.startswith("521"):
        digits = digits[3:]
    elif len(digits) == 13 and digits[:3] in ("044", "045"):
        digits = digits[3:]
    if len(digits) < 8:
        raise CustomerError("el teléfono necesita al menos 8 dígitos")
    return digits


def norm_code(value: str) -> str:
    return re.sub(r"[^0-9A-Z]", "", value.upper())


async def new_code(db: AsyncSession) -> str:
    for _ in range(50):
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LEN))
        if (await db.execute(select(Customer.id).where(Customer.code == code))).first() is None:
            return code
    raise CustomerError("no se pudo generar un código de cliente")  # pragma: no cover


async def ensure_unique_phone(db: AsyncSession, phone: str | None, exclude_id: int | None = None) -> None:
    if phone is None:
        return
    q = select(Customer.id).where(Customer.phone == phone)
    if exclude_id:
        q = q.where(Customer.id != exclude_id)
    if (await db.execute(q)).first():
        raise CustomerError("ese teléfono ya es de otro cliente")


async def search(db: AsyncSession, q: str, limit: int = 20) -> list[Customer]:
    """Phone, email, name or customer code (R2.1). Exact code/phone first."""
    q = (q or "").strip()
    base = select(Customer).where(Customer.anonymized_at.is_(None))
    if not q:
        return (await db.execute(base.order_by(Customer.last_activity_at.desc().nullslast(), Customer.id.desc())
                                 .limit(limit))).scalars().all()
    exact = []
    code = norm_code(q)
    if len(code) == CODE_LEN:
        exact += (await db.execute(base.where(Customer.code == code))).scalars().all()
    digits = re.sub(r"\D", "", q)
    conds = [Customer.email.ilike(f"%{q}%")] + [Customer.name.ilike(f"%{w}%") for w in [q]]
    if len(digits) >= 4:
        conds.append(Customer.phone.like(f"%{digits[-10:]}%"))
    words = q.split()
    if len(words) > 1:
        conds.append(func.lower(Customer.name).like("%" + "%".join(w.lower() for w in words) + "%"))
    rest = (await db.execute(base.where(or_(*conds)).order_by(Customer.name).limit(limit))).scalars().all()
    seen, out = set(), []
    for c in exact + list(rest):
        if c.id not in seen:
            seen.add(c.id)
            out.append(c)
    return out[:limit]


async def anonymize(db: AsyncSession, c: Customer) -> None:
    """R11.2: remove personal data, keep ledger totals and sales."""
    c.name, c.email, c.phone = "Cliente eliminado", f"deleted-{c.id}@invalid", None
    c.birthday_month = c.birthday_day = None
    c.notes, c.marketing_opt_in, c.is_active = None, False, False
    c.anonymized_at = datetime.utcnow()
    c.token_version += 1  # ends any session
    from sqlalchemy import delete
    from app.models.account import LoginMethod
    await db.execute(delete(LoginMethod).where(LoginMethod.customer_id == c.id))
    await db.flush()


def to_dict(c: Customer, full: bool = False) -> dict:
    out = {"id": c.id, "code": c.code, "name": c.name, "email": c.email, "phone": c.phone,
           "credit_cents": c.credit_balance_cents, "points_cents": c.points_balance_cents,
           "points": int(c.points_balance_cents / 100), "active": c.is_active, "anonymized": c.anonymized_at is not None,
           "last_activity_at": c.last_activity_at.isoformat() if c.last_activity_at else None}
    if full:
        out.update(birthday_month=c.birthday_month, birthday_day=c.birthday_day, notes=c.notes, locale=c.locale,
                   marketing_opt_in=c.marketing_opt_in, privacy_accepted_at=c.privacy_accepted_at.isoformat() if c.privacy_accepted_at else None,
                   created_at=c.created_at.isoformat() if c.created_at else None)
    return out
