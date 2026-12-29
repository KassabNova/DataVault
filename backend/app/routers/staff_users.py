"""Owner manages staff accounts; staff create customer accounts (E0 R1, R2.2)."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.account import LoginMethod, StaffUser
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


class CustomerCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: str
    phone: str | None = None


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


@router.post("/api/v1/customers", status_code=201)
async def create_customer(body: CustomerCreate, db: AsyncSession = Depends(get_db),
                          staff: StaffUser = Depends(require_staff), who: Actor = Depends(actor)):
    try:
        customer = await accounts.create_customer_by_staff(db, body.name, body.email, body.phone, staff)
    except accounts.EmailTaken as exc:
        await db.rollback()
        raise HTTPException(409, str(exc))
    except accounts.AccountError as exc:
        await db.rollback()
        raise HTTPException(422, str(exc))
    await log_action(db, "customer", customer.id, "create", {"email": customer.email}, actor=who)
    await db.commit()
    return {"id": customer.id, "name": customer.name, "email": customer.email, "phone": customer.phone}
