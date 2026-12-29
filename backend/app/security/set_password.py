"""Set-password and reset links (E0 R2.3–R2.5). Only a SHA-256 of the token is
stored; the token itself exists only in the email."""
import hashlib
import secrets
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import PasswordToken

LIFETIME = timedelta(hours=48)


class InvalidLink(ValueError):
    pass


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _owner(staff_id: int | None, customer_id: int | None):
    return (PasswordToken.staff_user_id == staff_id) if staff_id else (PasswordToken.customer_id == customer_id)


async def create(db: AsyncSession, *, staff_id: int | None = None, customer_id: int | None = None,
                 purpose: str = "set", created_by: int | None = None) -> str:
    """New link; earlier unused links for the same account stop working."""
    now = datetime.utcnow()
    await db.execute(update(PasswordToken).where(_owner(staff_id, customer_id), PasswordToken.used_at.is_(None))
                     .values(used_at=now))
    token = secrets.token_urlsafe(32)
    db.add(PasswordToken(staff_user_id=staff_id, customer_id=customer_id, token_hash=_hash(token), purpose=purpose,
                         expires_at=now + LIFETIME, created_by_staff_id=created_by))
    await db.flush()
    return token


async def consume(db: AsyncSession, token: str) -> PasswordToken:
    row = (await db.execute(select(PasswordToken).where(PasswordToken.token_hash == _hash(token)))).scalar_one_or_none()
    now = datetime.utcnow()
    if row is None or row.used_at is not None or row.expires_at < now:
        raise InvalidLink("el enlace no es válido o ya venció; pide uno nuevo")
    row.used_at = now
    return row
