"""Cash drawer (E1 R9). Staff routes."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.account import StaffUser
from app.models.sku import Shift
from app.security.deps import Actor, actor, require_staff
from app.services import shifts as svc
from app.services.audit import log_action

router = APIRouter(prefix="/api/v1/shifts", tags=["shifts"])


class OpenIn(BaseModel):
    opening_cash_cents: int = Field(..., ge=0)
    notes: str | None = None


class MovementIn(BaseModel):
    amount_cents: int  # > 0 cash in, < 0 cash out
    reason: str = Field(..., min_length=1, max_length=200)


class CloseIn(BaseModel):
    counted_cash_cents: int = Field(..., ge=0)
    notes: str | None = None


def _err(exc: svc.ShiftError):
    return HTTPException(409, str(exc))


@router.get("/current")
async def current(db: AsyncSession = Depends(get_db)):
    shift = await svc.current(db)
    return {"shift": await svc.report(db, shift) if shift else None}


@router.post("", status_code=201)
async def open_shift(body: OpenIn, db: AsyncSession = Depends(get_db), staff: StaffUser = Depends(require_staff),
                     who: Actor = Depends(actor)):
    try:
        shift = await svc.open_shift(db, body.opening_cash_cents, staff.id, body.notes)
    except svc.ShiftError as exc:
        await db.rollback()
        raise _err(exc)
    await log_action(db, "shift", shift.id, "open", {"opening_cash_cents": body.opening_cash_cents}, actor=who)
    await db.commit()
    return await svc.report(db, shift)


@router.post("/current/cash-movements", status_code=201)
async def movement(body: MovementIn, db: AsyncSession = Depends(get_db), staff: StaffUser = Depends(require_staff),
                   who: Actor = Depends(actor)):
    try:
        mv = await svc.add_movement(db, body.amount_cents, body.reason, staff.id)
    except svc.ShiftError as exc:
        await db.rollback()
        raise _err(exc)
    await log_action(db, "shift", mv.shift_id, "cash_movement", body.model_dump(), actor=who)
    await db.commit()
    return await svc.report(db, await db.get(Shift, mv.shift_id))


@router.post("/current/close")
async def close(body: CloseIn, db: AsyncSession = Depends(get_db), staff: StaffUser = Depends(require_staff),
                who: Actor = Depends(actor)):
    try:
        shift = await svc.close_shift(db, body.counted_cash_cents, staff.id, body.notes)
    except svc.ShiftError as exc:
        await db.rollback()
        raise _err(exc)
    await log_action(db, "shift", shift.id, "close", {"counted_cash_cents": body.counted_cash_cents,
                                                      "difference_cents": shift.difference_cents}, actor=who)
    await db.commit()
    return await svc.report(db, shift)


@router.get("")
async def list_shifts(limit: int = 30, db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(Shift).order_by(Shift.id.desc()).limit(min(limit, 200)))).scalars().all()
    names = await svc.staff_names(db, {i for s in rows for i in (s.opened_by, s.closed_by) if i})
    totals = await svc.sales_totals(db, [s.id for s in rows])
    return [{"id": s.id, "opened_by_name": names.get(s.opened_by), "closed_by_name": names.get(s.closed_by),
             "sales_count": totals.get(s.id, (0, 0))[0], "sales_total_cents": totals.get(s.id, (0, 0))[1], "status": s.status, "opened_at": s.opened_at.isoformat() if s.opened_at else None,
             "closed_at": s.closed_at.isoformat() if s.closed_at else None, "opening_cash_cents": s.opening_cash_cents,
             "counted_cash_cents": s.counted_cash_cents, "expected_cash_cents": s.expected_cash_cents,
             "difference_cents": s.difference_cents} for s in rows]


@router.get("/{shift_id}")
async def get_shift(shift_id: int, db: AsyncSession = Depends(get_db)):
    shift = await db.get(Shift, shift_id)
    if shift is None:
        raise HTTPException(404, "turno no encontrado")
    return await svc.report(db, shift)
