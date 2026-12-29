"""Login, registration and password links for staff and customers (E0 task 6,
E8 R3). Public routes; `/me` needs a token."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.security.deps import _account, bearer, client_ip
from app.security.passwords import WeakPassword
from app.security.set_password import InvalidLink
from app.services import accounts
from app.services.audit import log_action

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class RegisterBody(BaseModel):
    email: str
    password: str
    name: str = Field(..., min_length=1, max_length=120)
    phone: str | None = None
    marketing_opt_in: bool = False


class LoginBody(BaseModel):
    email: str
    password: str
    remember: bool = False


class ResetBody(BaseModel):
    email: str


class SetPasswordBody(BaseModel):
    token: str
    password: str


def _out(session: accounts.Session) -> dict:
    acc = accounts.account_dict(session)
    # `customer` kept for the shop pages written before staff accounts existed.
    out = {"token": session.token, "expires_at": session.expires_at.isoformat(), "role": session.role, "account": acc}
    if session.typ == "customer":
        out["customer"] = {"id": acc["id"], "email": acc["email"], "name": acc["name"]}
    return out


@router.post("/register", status_code=201)
async def register(body: RegisterBody, db: AsyncSession = Depends(get_db)):
    try:
        session = await accounts.register_customer(db, body.name, body.email, body.password, body.phone,
                                                   body.marketing_opt_in)
    except accounts.EmailTaken as exc:
        await db.rollback()
        raise HTTPException(409, str(exc))
    except (accounts.AccountError, WeakPassword) as exc:
        await db.rollback()
        raise HTTPException(422, str(exc))
    await db.commit()
    return _out(session)


@router.post("/login")
async def login(body: LoginBody, request: Request, db: AsyncSession = Depends(get_db)):
    try:
        session = await accounts.login(db, body.email, body.password, body.remember)
    except accounts.LoginFailed as exc:
        await db.rollback()
        raise HTTPException(401, str(exc))
    if session.typ == "staff":
        from app.security.deps import Actor
        await log_action(db, "staff_user", session.account.id, "login", actor=Actor(session.account, client_ip(request)))
    await db.commit()
    return _out(session)


@router.post("/request-reset", status_code=202)
async def request_reset(body: ResetBody, db: AsyncSession = Depends(get_db)):
    await accounts.request_reset(db, body.email)
    await db.commit()
    return {"message": "si el correo tiene una cuenta, te enviamos un enlace para cambiar la contraseña"}


@router.post("/set-password")
async def set_password(body: SetPasswordBody, db: AsyncSession = Depends(get_db)):
    try:
        session = await accounts.set_password_with_link(db, body.token, body.password)
    except InvalidLink as exc:
        await db.rollback()
        raise HTTPException(400, str(exc))
    except WeakPassword as exc:
        await db.rollback()
        raise HTTPException(422, str(exc))
    await db.commit()
    return _out(session)


@router.get("/me")
async def me(token: str | None = Depends(bearer), db: AsyncSession = Depends(get_db)):
    claims, account = await _account(token, db)
    if account is None:
        raise HTTPException(401, "inicia sesión")
    return accounts.account_dict(account=account)
