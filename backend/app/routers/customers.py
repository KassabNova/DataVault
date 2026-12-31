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
from app.security.deps import get_current_customer
from app.services.auth import require_customer as require_customer_dep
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


@router.get("/{cid}/tournaments")
async def customer_tournaments(cid: int, db: AsyncSession = Depends(get_db)):
    """E3 R10.1: events played, with date, final place, record and prizes."""
    from app.tournaments import history
    await _get(db, cid)
    return await history.for_customer(db, cid)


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


class AttendanceIn(BaseModel):
    customer_id: int
    tournament_id: int


@loyalty_router.post("/tournament-attendance")
async def tournament_attendance(body: AttendanceIn, db: AsyncSession = Depends(get_db), staff: StaffUser = Depends(require_staff)):
    """R5.6, for E3: flat points for attending; repeating the call awards nothing."""
    from app.services import loyalty
    c = await _get(db, body.customer_id)
    awarded = await loyalty.tournament_attendance(db, c, body.tournament_id, staff.id)
    await db.commit()
    return {"awarded_cents": awarded, "customer": svc.to_dict(c)}


class PrizeIn(BaseModel):
    customer_id: int
    tournament_id: int
    amount_cents: int = Field(..., gt=0)
    note: str | None = None


@loyalty_router.post("/tournament-prize")
async def tournament_prize(body: PrizeIn, db: AsyncSession = Depends(get_db), staff: StaffUser = Depends(require_staff),
                           who: Actor = Depends(actor)):
    """R4.3, for E3: store credit as a tournament prize."""
    c = await _get(db, body.customer_id)
    await ledger.post(db, c.id, "credit", body.amount_cents, "tournament_prize", ref_type="tournament",
                      ref_id=body.tournament_id, staff_id=staff.id, note=body.note)
    await log_action(db, "customer", c.id, "tournament_prize", body.model_dump(), actor=who)
    await db.commit()
    return {"customer": svc.to_dict(c)}


public_router = APIRouter(prefix="/api/v1/public", tags=["customers"])


class UnsubIn(BaseModel):
    t: str


@public_router.post("/unsubscribe")
async def unsubscribe(body: UnsubIn, db: AsyncSession = Depends(get_db)):
    """R9.2: the link in marketing emails turns off marketing_opt_in, no login."""
    from app.loyalty.reengagement import check_unsubscribe
    cid = check_unsubscribe(body.t)
    c = await db.get(Customer, cid) if cid else None
    if c is None:
        raise HTTPException(400, "el enlace no es válido")
    c.marketing_opt_in = False
    await log_action(db, "customer", c.id, "unsubscribe", user="link")
    await db.commit()
    return {"ok": True, "name": c.name.split(" ")[0]}


@public_router.get("/me/tournaments")
async def my_tournaments(db: AsyncSession = Depends(get_db), customer: Customer = Depends(require_customer_dep)):
    from app.tournaments import history
    return await history.for_customer(db, customer.id)


@public_router.get("/me/loyalty")
async def my_loyalty(db: AsyncSession = Depends(get_db), customer: Customer = Depends(require_customer_dep)):
    """R8.1: the logged-in customer's balances, history and code with its QR (SVG).
    The QR holds only the code, so the counter's scanner types it into the customer search."""
    import segno
    c = await db.get(Customer, customer.id)
    if c.code is None:
        c.code = await svc.new_code(db)
        await db.commit()
    rows = (await db.execute(select(LedgerEntry).where(LedgerEntry.customer_id == c.id)
                             .order_by(LedgerEntry.id.desc()).limit(100))).scalars().all()
    qr = segno.make_qr(c.code, error="m").svg_inline(scale=8, border=2, omitsize=True, dark="#0b0614", light="#ffffff")
    return {**svc.to_dict(c, full=True), "qr_svg": qr,
            "terms_version_accepted": c.terms_version_accepted,
            "rules": {"redeem_step": int(await get_setting(db, "points_redeem_step")),
                      "redeem_max_pct": int(await get_setting(db, "points_redeem_max_pct"))},
            "history": [{"id": r.id, "account": r.account, "delta_cents": r.delta_cents, "balance_after_cents": r.balance_after_cents,
                         "reason": REASON_LABEL.get(r.reason, r.reason), "note": r.note if r.ref_type in ("sale", "sale_return", "trade_in") else None,
                         "created_at": r.created_at.isoformat() if r.created_at else None} for r in rows]}


class PrefsIn(BaseModel):
    marketing_opt_in: bool | None = None
    birthday_month: int | None = Field(None, ge=1, le=12)
    birthday_day: int | None = Field(None, ge=1, le=31)
    accept_terms: bool = False


@public_router.patch("/me/loyalty")
async def my_prefs(body: PrefsIn, db: AsyncSession = Depends(get_db), customer: Customer = Depends(require_customer_dep)):
    """Customers set their own marketing consent and birthday, and accept the current terms."""
    from datetime import datetime
    c = await db.get(Customer, customer.id)
    data = body.model_dump(exclude_unset=True)
    if "marketing_opt_in" in data:
        c.marketing_opt_in = bool(data["marketing_opt_in"])
    if "birthday_month" in data or "birthday_day" in data:
        if c.last_birthday_award_year is None or not c.birthday_month:  # one change; birthday can't be moved to farm points
            c.birthday_month, c.birthday_day = data.get("birthday_month", c.birthday_month), data.get("birthday_day", c.birthday_day)
        elif (data.get("birthday_month"), data.get("birthday_day")) != (c.birthday_month, c.birthday_day):
            raise HTTPException(409, "para cambiar tu cumpleaños pídelo en tienda")
    if body.accept_terms:
        c.privacy_accepted_at = datetime.utcnow()
        c.terms_version_accepted = str(await get_setting(db, "loyalty_terms_version"))
    await db.commit()
    return {"ok": True}


@public_router.get("/loyalty/terms")
async def loyalty_terms(db: AsyncSession = Depends(get_db)):
    """R11.1: privacy notice and program terms, owner-editable."""
    return {"privacy": await get_setting(db, "privacy_notice_text"), "terms": await get_setting(db, "loyalty_terms_text"),
            "version": await get_setting(db, "loyalty_terms_version")}


# --- E11 R6: stock alerts («Avísame») -------------------------------------------------------------------------

class AlertIn(BaseModel):
    card_id: str = Field(min_length=1, max_length=200)
    finish: str | None = Field(default=None, max_length=20)
    any_printing: bool = False
    max_price_cents: int | None = Field(default=None, ge=1, le=100_000_000)


class AlertRemoveIn(BaseModel):
    t: str = Field(min_length=3, max_length=100)


@public_router.get("/me/alerts")
async def my_alerts(db: AsyncSession = Depends(get_db), customer: Customer = Depends(require_customer_dep)):
    from app.models.customer import StockAlert
    from app.services import stock_alerts
    rows = (await db.execute(select(StockAlert).where(StockAlert.customer_id == customer.id, StockAlert.removed_at.is_(None))
                             .order_by(StockAlert.notified_at.is_not(None), StockAlert.id.desc()).limit(200))).scalars().all()
    return await stock_alerts.describe(db, list(rows))


@public_router.post("/me/alerts", status_code=201)
async def add_alert(body: AlertIn, db: AsyncSession = Depends(get_db), customer: Customer = Depends(require_customer_dep)):
    from app.services import stock_alerts
    try:
        a = await stock_alerts.create(db, customer.id, body.card_id, body.finish, body.any_printing, body.max_price_cents)
    except stock_alerts.AlertError as e:
        raise HTTPException(400, str(e))
    await db.commit()
    return (await stock_alerts.describe(db, [a]))[0]


@public_router.delete("/me/alerts/{alert_id}", status_code=204)
async def remove_alert(alert_id: int, db: AsyncSession = Depends(get_db), customer: Customer = Depends(require_customer_dep)):
    from datetime import datetime as _dt
    from app.models.customer import StockAlert
    a = await db.get(StockAlert, alert_id)
    if a is None or a.customer_id != customer.id:
        raise HTTPException(404, "aviso no encontrado")
    a.removed_at = a.removed_at or _dt.utcnow()
    await db.commit()


@public_router.post("/stock-alerts/remove")
async def remove_alert_by_link(body: AlertRemoveIn, db: AsyncSession = Depends(get_db)):
    """The «ya no me avises» link in the email: no login, signed token for one alert."""
    from datetime import datetime as _dt
    from app.models.customer import StockAlert
    from app.services import stock_alerts
    aid = stock_alerts.check_remove_token(body.t)
    a = await db.get(StockAlert, aid) if aid else None
    if a is None:
        raise HTTPException(400, "el enlace no es válido")
    a.removed_at = a.removed_at or _dt.utcnow()
    await db.commit()
    return {"ok": True, **(await stock_alerts.describe(db, [a]))[0]}


@router.get("/stock-alerts/demand")
async def alert_demand(db: AsyncSession = Depends(get_db)):
    """Staff: most wanted cards right now (open «Avísame» alerts)."""
    from app.services import stock_alerts
    return await stock_alerts.demand(db)


# --- E12 «Voy a ir» ------------------------------------------------------------------------------------------

class VisitIn(BaseModel):
    day: str = Field(min_length=10, max_length=10)
    period: str = Field(max_length=10)


@public_router.get("/visits")
async def visits(db: AsyncSession = Depends(get_db), customer: Customer | None = Depends(get_current_customer)):
    """How many said they'll come, per day and part of the day (no names). Logged in: also your own marks."""
    from app.services import visits as v
    return await v.week(db, customer.id if customer else None)


@public_router.post("/me/visits", status_code=201)
async def mark_visit(body: VisitIn, db: AsyncSession = Depends(get_db), customer: Customer = Depends(require_customer_dep)):
    from app.services import visits as v
    try:
        await v.mark(db, customer.id, body.day, body.period)
    except v.VisitError as e:
        raise HTTPException(400, str(e))
    await db.commit()
    return await v.week(db, customer.id)


@public_router.delete("/me/visits")
async def unmark_visit(day: str, period: str, db: AsyncSession = Depends(get_db), customer: Customer = Depends(require_customer_dep)):
    from app.services import visits as v
    await v.unmark(db, customer.id, day, period)
    await db.commit()
    return await v.week(db, customer.id)
