"""Session tokens (JWT). Claims: sub, typ (staff|customer), role, ver, exp."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt

from app.config import secret_key

ALGORITHM = "HS256"
STAFF_HOURS = 12
CUSTOMER_DAYS = 30
REMEMBER_DAYS = 7  # staff "mantener mi sesión"; customers always get 30 days


@dataclass(frozen=True)
class Claims:
    sub: int
    typ: str
    role: str
    ver: int


def issue(sub: int, typ: str, role: str, ver: int, remember: bool = False) -> tuple[str, datetime]:
    if typ == "staff":
        life = timedelta(days=REMEMBER_DAYS) if remember else timedelta(hours=STAFF_HOURS)
    else:
        life = timedelta(days=CUSTOMER_DAYS)
    exp = datetime.now(timezone.utc) + life
    token = jwt.encode({"sub": str(sub), "typ": typ, "role": role, "ver": ver, "exp": exp},
                       secret_key(), algorithm=ALGORITHM)
    return token, exp


def read(token: str) -> Claims | None:
    try:
        p = jwt.decode(token, secret_key(), algorithms=[ALGORITHM])
        return Claims(int(p["sub"]), p["typ"], p["role"], int(p.get("ver", 0)))
    except (JWTError, KeyError, ValueError, TypeError):
        return None
