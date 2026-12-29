"""FastAPI dependencies for the current account (E0 R1, R3)."""
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.account import StaffUser
from app.models.customer import Customer
from app.security import tokens

_bearer = OAuth2PasswordBearer(tokenUrl="/api/v1/public/auth/login", auto_error=False)
COOKIE = "s7_session"


async def bearer(request: Request, header: str | None = Depends(_bearer)) -> str | None:
    """The session token: Authorization header (API clients, tests) or the
    HttpOnly session cookie the site uses."""
    return header or request.cookies.get(COOKIE)


def _trusted(peer: str | None) -> bool:
    import ipaddress
    if not peer:
        return False
    try:
        addr = ipaddress.ip_address(peer)
    except ValueError:
        return False
    for item in settings.trusted_proxies.split(","):
        item = item.strip()
        if not item:
            continue
        try:
            if addr in ipaddress.ip_network(item, strict=False):
                return True
        except ValueError:
            continue
    return False


def client_ip(request: Request) -> str | None:
    """The visitor's IP. Forwarding headers (CF-Connecting-IP from cloudflared,
    X-Real-IP from the nginx container) count only when the direct peer is a
    trusted proxy (TCG_TRUSTED_PROXIES: addresses or CIDR ranges)."""
    peer = request.client.host if request.client else None
    if _trusted(peer):
        for header in ("cf-connecting-ip", "x-real-ip"):
            value = request.headers.get(header)
            if value:
                return value.strip()
    return peer


async def _account(token: str | None, db: AsyncSession):
    claims = tokens.read(token) if token else None
    if claims is None:
        return None, None
    model = StaffUser if claims.typ == "staff" else Customer if claims.typ == "customer" else None
    if model is None:
        return None, None
    account = await db.get(model, claims.sub)
    if account is None or not account.is_active or account.token_version != claims.ver:
        return None, None
    return claims, account


async def current_staff(token: str | None = Depends(bearer), db: AsyncSession = Depends(get_db)) -> StaffUser | None:
    claims, account = await _account(token, db)
    return account if claims and claims.typ == "staff" else None


async def get_current_customer(token: str | None = Depends(bearer), db: AsyncSession = Depends(get_db)) -> Customer | None:
    claims, account = await _account(token, db)
    return account if claims and claims.typ == "customer" else None


async def require_customer(customer: Customer | None = Depends(get_current_customer)) -> Customer:
    if customer is None:
        raise HTTPException(401, "inicia sesión")
    return customer


async def require_staff(staff: StaffUser | None = Depends(current_staff)) -> StaffUser:
    if staff is None:
        raise HTTPException(401, "inicia sesión como staff")
    return staff


async def require_owner(staff: StaffUser = Depends(require_staff)) -> StaffUser:
    if staff.role != "owner":
        raise HTTPException(403, "solo el dueño puede hacer esto")
    return staff


@dataclass
class Actor:
    """Who is acting, for the audit log: a staff user, or "staff" until routes are protected (E0 task 7)."""
    staff: StaffUser | None
    ip: str | None

    @property
    def label(self) -> str:
        return self.staff.email if self.staff else "staff"


async def actor(request: Request, staff: StaffUser | None = Depends(current_staff)) -> Actor:
    return Actor(staff, client_ip(request))
