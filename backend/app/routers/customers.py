"""Customers at the counter (E2 R1–R4, R11.2). Staff routes."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.account import StaffUser
from app.models.customer import Customer, LedgerEntry
from app.models.sale import Sale
from app.security.deps import Actor, actor, require_staff
from app.services import accounts, ledger
from app.services import customers as svc
from app.services.audit import log_action
from app.settings_registry import get_setting

router = APIRouter(prefix="/api/v1/customers", tags=["customers"])
loyalty_router = APIRouter(prefix="/api/v1/loyalty", tags=["customers"])

REASON_LABEL = {
    "trade_in": "Compra de cartas", "refund": "Reembolso", "tournament_prize": "Premio de torneo", "sale_payment": "Pago en tienda",
    "void_reversal": "Anulación", "return": "Devolución", "adjustment": "Ajuste", "migration": "Saldo inicial",
    "sale_earn": "Compra", "cash_bonus": "Bono efectivo", "redeem": "Canje", "tournament_attendance": "Torneo", "birthday": "Cumpleaños",
}


async def _get(db, cid: int) -> Customer:
    c = await db.get(Customer, cid)
    if c is None:
        raise HTTPException(404, "cliente no encontrado")
    return c


@router.get("")
async def search(q: str = "", limit: int = Query(20, ge=1, le=100), db: AsyncSession = Depends(get_db)):
    return [svc.to_dict(c) for c in await svc.search(db, q, limit)]


class CustomerIn(BaseModel):
    name: str = Field(..., min_length=1)
    email: str
    phone: str | None = None


@router.post("", status_code=201)
async def create(body: CustomerIn, db: AsyncSession = Depends(get_db), staff: StaffUser = Depends(require_staff),
                 who: Actor = Depends(actor)):
    """Quick create at the counter; the customer gets a set-password link by email."""
    try:
        c = await accounts.create_customer_by_staff(db, body.name, body.email, body.phone, staff)
    except accounts.EmailTaken as exc:
        await db.rollback()
        raise HTTPException(409, str(exc))
    except accounts.AccountError as exc:
        await db.rollback()
        raise HTTPException(422, str(exc))
    await log_action(db, "customer", c.id, "create", {"email": c.email}, actor=who)
    await db.commit()
    return svc.to_dict(c, full=True)


@router.get("/{cid}")
async def detail(cid: int, db: AsyncSession = Depends(get_db)):
    c = await _get(db, cid)
    out = svc.to_dict(c, full=True)
    sales = (await db.execute(select(Sale).where(Sale.customer_id == cid).order_by(Sale.id.desc()).limit(20))).scalars().all()
    out["sales"] = [{"id": s.id, "number": s.number, "status": s.status, "total_cents": s.total_cents,
                     "points_earned_cents": s.points_earned_cents, "created_at": s.created_at.isoformat() if s.created_at else None}
                    for s in sales]
    out["sales_total_cents"] = (await db.execute(select(func.coalesce(func.sum(Sale.total_cents), 0)).where(
        Sale.customer_id == cid, Sale.status == "completed"))).scalar_one()
    return out


class CustomerPatch(BaseModel):
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    birthday_month: int | None = Field(None, ge=1, le=12)
    birthday_day: int | None = Field(None, ge=1, le=31)
    notes: str | None = None
    marketing_opt_in: bool | None = None
    locale: str | None = Field(None, pattern="^(es|en)$")


@router.patch("/{cid}")
async def edit(cid: int, body: CustomerPatch, db: AsyncSession = Depends(get_db), staff: StaffUser = Depends(require_staff),
               who: Actor = Depends(actor)):
    c = await _get(db, cid)
    if c.anonymized_at:
        raise HTTPException(409, "este cliente fue eliminado")
    data = body.model_dump(exclude_unset=True)
    try:
        if "phone" in data:
            data["phone"] = svc.norm_phone(data["phone"])
            await svc.ensure_unique_phone(db, data["phone"], exclude_id=c.id)
        new_email = None
        if data.get("email") and accounts.norm_email(data["email"]) != c.email:
            new_email = accounts.norm_email(data.pop("email"))
            if (await db.execute(select(Customer.id).where(Customer.email == new_email))).first():
                raise accounts.EmailTaken("ya hay un cliente con ese correo")
        data.pop("email", None)
        if "name" in data and not (data["name"] or "").strip():
            raise accounts.AccountError("falta el nombre")
        for k, v in data.items():
            setattr(c, k, v.strip() if isinstance(v, str) and k in ("name", "notes") else v)
        if new_email:  # R1.4: a new address gets a new set-password link and old sessions end
            c.email, c.email_verified_at = new_email, None
            c.token_version += 1
            from app import email
            from app.security import set_password as links
            token = await links.create(db, customer_id=c.id, created_by=staff.id)
            await email.send(db, new_email, "set_password", c.locale, name=c.name, url=accounts.link_url(token))
    except accounts.EmailTaken as exc:
        await db.rollback()
        raise HTTPException(409, str(exc))
    except accounts.AccountError as exc:
        await db.rollback()
        raise HTTPException(422, str(exc))
    changes = body.model_dump(exclude_unset=True)
    changes.pop("notes", None)
    await log_action(db, "customer", c.id, "update", changes, actor=who)
    await db.commit()
    return svc.to_dict(c, full=True)


@router.get("/{cid}/ledger")
async def ledger_entries(cid: int, account: str | None = None, limit: int = Query(100, ge=1, le=500),
                         db: AsyncSession = Depends(get_db)):
    await _get(db, cid)
    q = select(LedgerEntry).where(LedgerEntry.customer_id == cid)
    if account:
        q = q.where(LedgerEntry.account == account)
    rows = (await db.execute(q.order_by(LedgerEntry.id.desc()).limit(limit))).scalars().all()
    names = dict((await db.execute(select(StaffUser.id, StaffUser.name).where(
        StaffUser.id.in_({r.staff_user_id for r in rows if r.staff_user_id})))).all())
    return [{"id": r.id, "account": r.account, "delta_cents": r.delta_cents, "balance_after_cents": r.balance_after_cents,
             "reason": r.reason, "reason_label": REASON_LABEL.get(r.reason, r.reason), "ref_type": r.ref_type, "ref_id": r.ref_id,
             "note": r.note, "staff_name": names.get(r.staff_user_id), "reverses_entry_id": r.reverses_entry_id,
             "created_at": r.created_at.isoformat() if r.created_at else None} for r in rows]


class AdjustIn(BaseModel):
    delta_cents: int
    note: str = Field(..., min_length=3, max_length=300)


async def _adjust(db, cid: int, account: str, body: AdjustIn, staff: StaffUser, who: Actor) -> dict:
    c = await _get(db, cid)
    if account == "credit" and abs(body.delta_cents) > int(await get_setting(db, "credit_adjust_owner_above_cents")) \
            and staff.role != "owner":
        raise HTTPException(403, "ajustes de crédito de ese tamaño solo los hace el dueño")
    try:
        entry = await ledger.post(db, c.id, account, body.delta_cents, "adjustment", ref_type="adjustment",
                                  staff_id=staff.id, note=body.note.strip())
    except ledger.LedgerError as exc:
        await db.rollback()
        raise HTTPException(409, str(exc))
    await log_action(db, "customer", c.id, f"{account}_adjustment", {"delta_cents": body.delta_cents, "note": body.note}, actor=who)
    await db.commit()
    return {"entry_id": entry.id, "customer": svc.to_dict(c)}


@router.post("/{cid}/credit-adjustments")
async def credit_adjust(cid: int, body: AdjustIn, db: AsyncSession = Depends(get_db), staff: StaffUser = Depends(require_staff),
                        who: Actor = Depends(actor)):
    return await _adjust(db, cid, "credit", body, staff, who)


@router.post("/{cid}/points-adjustments")
async def points_adjust(cid: int, body: AdjustIn, db: AsyncSession = Depends(get_db), staff: StaffUser = Depends(require_staff),
                        who: Actor = Depends(actor)):
    return await _adjust(db, cid, "points", body, staff, who)


class AnonymizeIn(BaseModel):
    confirm_balance: bool = False


@router.post("/{cid}/anonymize")
async def anonymize(cid: int, body: AnonymizeIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    c = await _get(db, cid)
    if c.anonymized_at:
        raise HTTPException(409, "ya fue eliminado")
    if (c.credit_balance_cents > 0 or c.points_balance_cents > 0) and not body.confirm_balance:
        raise HTTPException(409, {"message": "el cliente todavía tiene saldo; confirma que lo pierde", "code": "has_balance",
                                  "credit_cents": c.credit_balance_cents, "points_cents": c.points_balance_cents})
    await svc.anonymize(db, c)
    await log_action(db, "customer", c.id, "anonymize", {"credit_cents": c.credit_balance_cents,
                                                          "points_cents": c.points_balance_cents}, actor=who)
    await db.commit()
    return svc.to_dict(c, full=True)


@router.post("/{cid}/redeem-code")
async def redeem_code(cid: int, db: AsyncSession = Depends(get_db)):
    """R6.4: email a 6-digit code (10 minutes) for redeeming above the threshold."""
    from app.services import loyalty
    c = await _get(db, cid)
    if c.anonymized_at:
        raise HTTPException(409, "este cliente fue eliminado")
    await loyalty.send_code(db, c)
    await db.commit()
    return {"sent_to": c.email}


@loyalty_router.get("/rules")
async def loyalty_rules(db: AsyncSession = Depends(get_db)):
    """What the POS needs to show points before the sale: rates per category and limits."""
    from app.models.sku import SkuCategory
    from app.services import loyalty
    cats = (await db.execute(select(SkuCategory.id))).scalars().all()
    return {**await loyalty.rules(db), "rates_bp": {c: await loyalty.rate_bp(db, c) for c in cats}}
