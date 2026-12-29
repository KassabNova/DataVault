"""Owner manages staff accounts; staff create customer accounts (E0 R1, R2.2)."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.account import LoginMethod, StaffUser
from app.models.customer import Customer
from app.security.deps import Actor, actor, require_owner, require_staff
from app.services import accounts
from app.services.audit import log_action

router = APIRouter(tags=["staff users"])


class StaffCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: str
    role: str = "employee"


class StaffUpdate(BaseModel):
    name: str | None = None
    role: str | None = None
    is_active: bool | None = None


async def _row(db, s: StaffUser) -> dict:
    has_password = (await db.execute(select(LoginMethod.id).where(
        LoginMethod.staff_user_id == s.id, LoginMethod.provider == "password"))).first() is not None
    return {"id": s.id, "name": s.name, "email": s.email, "role": s.role, "is_active": s.is_active,
            "has_password": has_password, "last_login_at": s.last_login_at.isoformat() if s.last_login_at else None,
            "created_at": s.created_at.isoformat() if s.created_at else None}


@router.get("/api/v1/admin/staff-users")
async def list_staff(db: AsyncSession = Depends(get_db), _: StaffUser = Depends(require_owner)):
    rows = (await db.execute(select(StaffUser).order_by(StaffUser.is_active.desc(), StaffUser.name))).scalars().all()
    return [await _row(db, s) for s in rows]


@router.post("/api/v1/admin/staff-users", status_code=201)
async def create_staff(body: StaffCreate, db: AsyncSession = Depends(get_db),
                       owner: StaffUser = Depends(require_owner), who: Actor = Depends(actor)):
    try:
        staff, _ = await accounts.create_staff(db, body.name, body.email, body.role, created_by=owner)
    except accounts.EmailTaken as exc:
        await db.rollback()
        raise HTTPException(409, str(exc))
    except accounts.AccountError as exc:
        await db.rollback()
        raise HTTPException(422, str(exc))
    await log_action(db, "staff_user", staff.id, "create", {"email": staff.email, "role": staff.role}, actor=who)
    await db.commit()
    return await _row(db, staff)


@router.patch("/api/v1/admin/staff-users/{staff_id}")
async def update_staff(staff_id: int, body: StaffUpdate, db: AsyncSession = Depends(get_db),
                       owner: StaffUser = Depends(require_owner), who: Actor = Depends(actor)):
    staff = await db.get(StaffUser, staff_id)
    if staff is None:
        raise HTTPException(404, "no existe esa cuenta")
    try:
        await accounts.update_staff(db, staff, by=owner, **body.model_dump(exclude_unset=True))
    except accounts.AccountError as exc:
        await db.rollback()
        raise HTTPException(409, str(exc))
    await log_action(db, "staff_user", staff.id, "update", body.model_dump(exclude_unset=True), actor=who)
    await db.commit()
    return await _row(db, staff)


@router.post("/api/v1/admin/staff-users/{staff_id}/resend-link")
async def resend_link(staff_id: int, db: AsyncSession = Depends(get_db),
                      owner: StaffUser = Depends(require_owner), who: Actor = Depends(actor)):
    staff = await db.get(StaffUser, staff_id)
    if staff is None or not staff.is_active:
        raise HTTPException(404, "no existe esa cuenta o está desactivada")
    await accounts.resend_staff_link(db, staff, owner)
    await log_action(db, "staff_user", staff.id, "resend_link", actor=who)
    await db.commit()
    return {"message": f"enviamos un enlace a {staff.email}"}



# ---- registered customers (owner) -------------------------------------------------------------
# A customer is "registered" when they have at least one way to log in (password today, Google later).
# Customers the till creates without an online account stay on the Clientes page only.

class CustomerAccountUpdate(BaseModel):
    is_active: bool


def _iso(d):
    return d.isoformat() if d else None


@router.get("/api/v1/admin/customer-accounts")
async def list_customer_accounts(q: str | None = None, db: AsyncSession = Depends(get_db),
                                 _: StaffUser = Depends(require_owner)):
    last_login = func.max(LoginMethod.last_used_at).label("last_login")
    providers = func.group_concat(LoginMethod.provider).label("providers")
    stmt = (select(Customer, last_login, providers)
            .join(LoginMethod, LoginMethod.customer_id == Customer.id)
            .where(Customer.anonymized_at.is_(None))
            .group_by(Customer.id)
            .order_by(Customer.created_at.desc(), Customer.id.desc()))
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Customer.name.ilike(like), Customer.email.ilike(like), Customer.code.ilike(like)))
    rows = (await db.execute(stmt.limit(500))).all()
    out = [{"id": c.id, "name": c.name, "email": c.email, "code": c.code, "is_active": c.is_active,
            "email_verified": c.email_verified_at is not None, "marketing_opt_in": c.marketing_opt_in,
            "points": int(c.points_balance_cents / 100), "credit_cents": c.credit_balance_cents,
            "providers": sorted(set((p or "").split(","))) if p else [],
            "created_at": _iso(c.created_at), "last_login_at": _iso(ll)}
           for c, ll, p in rows]
    return {"total": len(out), "verified": sum(r["email_verified"] for r in out),
            "marketing": sum(r["marketing_opt_in"] for r in out), "rows": out}


@router.patch("/api/v1/admin/customer-accounts/{customer_id}")
async def update_customer_account(customer_id: int, body: CustomerAccountUpdate, db: AsyncSession = Depends(get_db),
                                  _: StaffUser = Depends(require_owner), who: Actor = Depends(actor)):
    c = await db.get(Customer, customer_id)
    if c is None or c.anonymized_at is not None:
        raise HTTPException(404, "no existe ese cliente")
    if c.is_active != body.is_active:
        c.is_active = body.is_active
        if not body.is_active:
            c.token_version = (c.token_version or 0) + 1   # signs them out everywhere
        await log_action(db, "customer", c.id, "activate" if body.is_active else "deactivate", actor=who)
        await db.commit()
    return {"id": c.id, "is_active": c.is_active}


@router.post("/api/v1/admin/customer-accounts/{customer_id}/send-verification")
async def send_customer_verification(customer_id: int, db: AsyncSession = Depends(get_db),
                                     owner: StaffUser = Depends(require_owner), who: Actor = Depends(actor)):
    c = await db.get(Customer, customer_id)
    if c is None or c.anonymized_at is not None or not c.is_active:
        raise HTTPException(404, "no existe ese cliente o su cuenta está desactivada")
    if c.email_verified_at is not None:
        raise HTTPException(409, "ese correo ya está verificado")
    await accounts.send_verification(db, c, by=owner)
    await log_action(db, "customer", c.id, "send_verification", actor=who)
    await db.commit()
    return {"message": f"enviamos el enlace de verificación a {c.email}"}
