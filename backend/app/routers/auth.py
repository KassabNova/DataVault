"""Login, registration and password links for staff and customers (E0 task 6,
E8 R3). Public routes; `/me` needs a token."""
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.security import rate_limit
from app.security.deps import COOKIE, _account, bearer, client_ip
from app.security.passwords import WeakPassword
from app.security.set_password import InvalidLink
from app.services import accounts
from app.services.audit import log_action

router = APIRouter(prefix="/api/v1/public/auth", tags=["auth"])


class RegisterBody(BaseModel):
    email: str
    password: str
    name: str = Field(..., min_length=1, max_length=120)
    phone: str | None = None
    marketing_opt_in: bool = False
    accept_terms: bool = False  # E2 R11.1: privacy notice and program terms shown on the form


class LoginBody(BaseModel):
    email: str
    password: str
    remember: bool = False


class ResetBody(BaseModel):
    email: str


class SetPasswordBody(BaseModel):
    token: str
    password: str


def _is_https(request: Request) -> bool:
    """HTTPS from the visitor's point of view: direct TLS, or Cloudflare's
    X-Forwarded-Proto through the tunnel. Store devices on http://<server-ip>
    get a non-Secure cookie so the POS works on the local network."""
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").lower() == "https"


def _set_cookie(response: Response, session: accounts.Session, request: Request) -> None:
    from datetime import datetime, timezone
    response.set_cookie(COOKIE, session.token, httponly=True, samesite="strict", path="/",
                        secure=_is_https(request),
                        max_age=int((session.expires_at - datetime.now(timezone.utc)).total_seconds()))


def _out(session: accounts.Session, response: Response, request: Request) -> dict:
    _set_cookie(response, session, request)
    acc = accounts.account_dict(session)
    # `customer` kept for the shop pages written before staff accounts existed.
    out = {"token": session.token, "expires_at": session.expires_at.isoformat(), "role": session.role, "account": acc}
    if session.typ == "customer":
        out["customer"] = {"id": acc["id"], "email": acc["email"], "name": acc["name"]}
    return out


@router.post("/register", status_code=201)
async def register(body: RegisterBody, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    if not body.accept_terms:
        raise HTTPException(422, "acepta el aviso de privacidad y los términos para crear tu cuenta")
    try:
        session = await accounts.register_customer(db, body.name, body.email, body.password, body.phone,
                                                   body.marketing_opt_in)
        from app.settings_registry import get_setting
        session.account.terms_version_accepted = str(await get_setting(db, "loyalty_terms_version"))
    except accounts.EmailTaken as exc:
        await db.rollback()
        raise HTTPException(409, str(exc))
    except (accounts.AccountError, WeakPassword) as exc:
        await db.rollback()
        raise HTTPException(422, str(exc))
    await db.commit()
    return _out(session, response, request)


@router.post("/login")
async def login(body: LoginBody, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    ip = client_ip(request) or "?"
    keys = (f"ip:{ip}", f"email:{body.email.strip().lower()}")
    wait = rate_limit.blocked(*keys)
    if wait:
        raise HTTPException(429, "demasiados intentos; espera unos minutos e intenta de nuevo",
                            headers={"Retry-After": str(wait)})
    try:
        session = await accounts.login(db, body.email, body.password, body.remember)
    except accounts.LoginFailed as exc:
        await db.rollback()
        rate_limit.record_failure(*keys)
        raise HTTPException(401, str(exc))
    rate_limit.clear(keys[1])
    if session.typ == "staff":
        from app.security.deps import Actor
        await log_action(db, "staff_user", session.account.id, "login", actor=Actor(session.account, client_ip(request)))
    await db.commit()
    return _out(session, response, request)


@router.post("/request-reset", status_code=202)
async def request_reset(body: ResetBody, db: AsyncSession = Depends(get_db)):
    await accounts.request_reset(db, body.email)
    await db.commit()
    return {"message": "si el correo tiene una cuenta, te enviamos un enlace para cambiar la contraseña"}


class VerifyEmailBody(BaseModel):
    token: str


@router.post("/verify-email")
async def verify_email(body: VerifyEmailBody, db: AsyncSession = Depends(get_db)):
    """Confirms a customer's email from the link in the welcome or verification email."""
    try:
        customer = await accounts.verify_email(db, body.token)
    except InvalidLink as exc:
        await db.rollback()
        raise HTTPException(400, str(exc))
    await db.commit()
    return {"ok": True, "name": customer.name.split(" ")[0], "email": customer.email}


@router.post("/set-password")
async def set_password(body: SetPasswordBody, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    try:
        session = await accounts.set_password_with_link(db, body.token, body.password)
    except InvalidLink as exc:
        await db.rollback()
        raise HTTPException(400, str(exc))
    except WeakPassword as exc:
        await db.rollback()
        raise HTTPException(422, str(exc))
    await db.commit()
    return _out(session, response, request)


@router.get("/me")
async def me(token: str | None = Depends(bearer), db: AsyncSession = Depends(get_db)):
    claims, account = await _account(token, db)
    if account is None:
        raise HTTPException(401, "inicia sesión")
    return accounts.account_dict(account=account)


@router.post("/logout")
async def logout(response: Response):
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}
