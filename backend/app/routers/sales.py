"""Sales, voids and returns (E1 tasks 5–6). Staff routes."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.customer import Customer
from app.models.sale import Sale
from app.models.sku import SaleLine, SalePayment, SaleReturn
from app.models.account import StaffUser
from app.security.deps import require_staff
from app.services import inventory
from app.services import returns as ret_svc
from app.services import sales as svc
from app.settings_registry import get_setting
from app.store_time import day_bounds_utc, today as store_today

router = APIRouter(prefix="/api/v1/sales", tags=["sales"])


class LineIn(BaseModel):
    sku_id: int | None = None
    description: str | None = None
    category_id: str | None = None
    quantity: int = Field(1, ge=1)
    unit_shelf_cents: int | None = Field(None, ge=0)
    line_discount_cents: int = Field(0, ge=0)
    line_discount_bp: int | None = Field(None, ge=0, le=10000)
    location_id: int | None = None
    tournament_player_id: int | None = None


class PaymentIn(BaseModel):
    method: str
    amount_cents: int = Field(..., gt=0)
    tendered_cents: int | None = Field(None, ge=0)
    reference: str | None = None


class SaleIn(BaseModel):
    lines: list[LineIn] = Field(..., min_length=1)
    payments: list[PaymentIn] = Field(..., min_length=1)
    ticket_discount_cents: int = Field(0, ge=0)
    ticket_discount_bp: int | None = Field(None, ge=0, le=10000)
    expected_total_cents: int | None = None
    notes: str | None = None
    customer_id: int | None = None                       # E2
    points_redeem_cents: int = Field(0, ge=0)            # E2: ticket discount paid with points
    redeem_code: str | None = None


async def sale_dict(db: AsyncSession, s: Sale, with_lines: bool = True) -> dict:
    out = {
        "id": s.id, "number": s.number, "status": s.status, "shift_id": s.shift_id, "customer_id": s.customer_id,
        "order_id": s.order_id, "subtotal_cents": s.subtotal_cents, "discount_cents": s.discount_cents,
        "net_cents": s.net_cents, "tax_cents": s.tax_cents, "total_cents": s.total_cents,
        "change_cents": s.change_cents, "notes": s.notes,
        "points_earned_cents": s.points_earned_cents, "points_redeemed_cents": s.points_redeemed_cents,
        "created_at": s.created_at.isoformat() if s.created_at else None,
        "voided_at": s.voided_at.isoformat() if s.voided_at else None, "void_reason": s.void_reason,
    }
    if with_lines:
        lines = (await db.execute(select(SaleLine).where(SaleLine.sale_id == s.id).order_by(SaleLine.seq))).scalars()
        pays = (await db.execute(select(SalePayment).where(SalePayment.sale_id == s.id).order_by(SalePayment.id))).scalars()
        out["lines"] = [{k: getattr(l, k) for k in (
            "seq", "sku_id", "description", "category_id", "quantity", "unit_shelf_cents", "line_discount_cents",
            "ticket_discount_cents", "total_cents", "tax_rate_bp", "net_cents", "tax_cents", "card_id",
            "condition", "finish", "tournament_player_id")} for l in lines]
        out["payments"] = [{k: getattr(p, k) for k in ("method", "amount_cents", "tendered_cents", "reference")} for p in pays]
        tax_by_rate: dict[int, dict] = {}
        for l in out["lines"]:
            b = tax_by_rate.setdefault(l["tax_rate_bp"], {"rate_bp": l["tax_rate_bp"], "net_cents": 0, "tax_cents": 0, "total_cents": 0})
            b["net_cents"] += l["net_cents"]
            b["tax_cents"] += l["tax_cents"]
            b["total_cents"] += l["total_cents"]
        out["tax_by_rate"] = sorted(tax_by_rate.values(), key=lambda b: b["rate_bp"])
        back = await ret_svc.returned_quantities(db, s.id)
        line_ids = (await db.execute(select(SaleLine.id).where(SaleLine.sale_id == s.id).order_by(SaleLine.seq))).scalars().all()
        for l, lid in zip(out["lines"], line_ids):
            l["id"] = lid
            l["returned_quantity"] = back.get(lid, 0)
        rets = (await db.execute(select(SaleReturn).where(SaleReturn.sale_id == s.id).order_by(SaleReturn.id))).scalars().all()
        out["returns"] = [await ret_svc.return_dict(db, r) for r in rets]
        staff = await db.get(StaffUser, s.staff_user_id) if s.staff_user_id else None
        out["staff_name"] = staff.name if staff else None
        c = await db.get(Customer, s.customer_id) if s.customer_id else None
        out["customer"] = {"id": c.id, "name": c.name, "code": c.code, "credit_cents": c.credit_balance_cents,
                           "points_cents": c.points_balance_cents} if c else None
    else:  # list row: enough to scan the day without opening each ticket
        out["methods"] = sorted(set((await db.execute(select(SalePayment.method).where(SalePayment.sale_id == s.id))).scalars()))
        out["item_count"] = (await db.execute(select(func.coalesce(func.sum(SaleLine.quantity), 0))
                                              .where(SaleLine.sale_id == s.id))).scalar_one()
        out["refunded_cents"] = (await db.execute(select(func.coalesce(func.sum(SaleReturn.refund_cents), 0))
                                                  .where(SaleReturn.sale_id == s.id))).scalar_one()
        staff = await db.get(StaffUser, s.staff_user_id) if s.staff_user_id else None
        out["staff_name"] = staff.name if staff else None
    return out


@router.post("", status_code=201)
async def create_sale(body: SaleIn, db: AsyncSession = Depends(get_db), staff: StaffUser = Depends(require_staff)):
    try:
        sale = await svc.complete_sale(
            db, [svc.LineRequest(**l.model_dump()) for l in body.lines],
            [svc.PaymentRequest(**p.model_dump()) for p in body.payments],
            ticket_discount_cents=body.ticket_discount_cents, ticket_discount_bp=body.ticket_discount_bp,
            expected_total_cents=body.expected_total_cents, notes=body.notes, staff_user_id=staff.id,
            customer_id=body.customer_id, points_redeem_cents=body.points_redeem_cents, redeem_code=body.redeem_code)
    except svc.TotalMismatch as exc:
        await db.rollback()
        raise HTTPException(409, {"message": str(exc), "expected": exc.expected, "actual": exc.actual})
    except svc.NoOpenShift as exc:
        await db.rollback()
        raise HTTPException(409, {"message": str(exc), "code": "no_open_shift"})
    except inventory.InsufficientStock as exc:
        await db.rollback()
        raise HTTPException(409, str(exc))
    except (svc.SaleError, inventory.InventoryError) as exc:
        await db.rollback()
        raise HTTPException(422, str(exc))
    await db.commit()
    return await sale_dict(db, sale)


@router.get("")
async def list_sales(day: date | None = None, status: str | None = None, q: str | None = None,
                     shift_id: int | None = None, method: str | None = None, page: int = Query(1, ge=1),
                     per_page: int = Query(50, ge=1, le=200), db: AsyncSession = Depends(get_db)):
    query = select(Sale)
    if shift_id:
        query = query.where(Sale.shift_id == shift_id)
    if method:
        query = query.where(Sale.id.in_(select(SalePayment.sale_id).where(SalePayment.method == method)))
    if day:
        start, end = day_bounds_utc(day)
        query = query.where(Sale.created_at >= start, Sale.created_at < end)
    if status:
        query = query.where(Sale.status == status)
    if q:
        query = query.where(Sale.number.like(f"%{q.strip()}%"))
    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    rows = (await db.execute(query.order_by(Sale.id.desc()).offset((page - 1) * per_page).limit(per_page))).scalars()
    return {"total": total, "items": [await sale_dict(db, s, with_lines=False) for s in rows]}


@router.get("/reports/daily")
async def daily_report(day: date | None = None, db: AsyncSession = Depends(get_db)):
    day = day or store_today()
    start, end = day_bounds_utc(day)
    done = select(Sale.id).where(Sale.created_at >= start, Sale.created_at < end, Sale.status == "completed")
    totals = (await db.execute(select(func.count(), func.coalesce(func.sum(Sale.total_cents), 0),
                                      func.coalesce(func.sum(Sale.tax_cents), 0)).where(Sale.id.in_(done)))).one()
    by_method = dict((await db.execute(select(SalePayment.method, func.sum(SalePayment.amount_cents))
                                       .where(SalePayment.sale_id.in_(done)).group_by(SalePayment.method))).all())
    by_category = dict((await db.execute(select(SaleLine.category_id, func.sum(SaleLine.total_cents))
                                         .where(SaleLine.sale_id.in_(done)).group_by(SaleLine.category_id))).all())
    voided = (await db.execute(select(func.count()).where(Sale.created_at >= start, Sale.created_at < end,
                                                          Sale.status == "voided"))).scalar_one()
    refunds = (await db.execute(select(func.count(), func.coalesce(func.sum(SaleReturn.refund_cents), 0))
                                .where(SaleReturn.created_at >= start, SaleReturn.created_at < end))).one()
    return {"date": day.isoformat(), "sales_count": totals[0], "total_cents": totals[1], "tax_cents": totals[2],
            "by_method_cents": by_method, "by_category_cents": by_category, "voided_count": voided,
            "returns_count": refunds[0], "returns_cents": refunds[1], "net_total_cents": totals[1] - refunds[1]}


@router.get("/return-policy")
async def return_policy(db: AsyncSession = Depends(get_db)):
    from app.settings_registry import get_setting
    return {"window_days": int(await get_setting(db, "return_window_days")),
            "damaged_only": bool(await get_setting(db, "returns_damaged_only"))}


@router.get("/{sale_id}")
async def get_sale(sale_id: int, db: AsyncSession = Depends(get_db)):
    sale = await db.get(Sale, sale_id)
    if sale is None:
        raise HTTPException(404, "sale not found")
    return await sale_dict(db, sale)


@router.get("/{sale_id}/receipt")
async def receipt(sale_id: int, db: AsyncSession = Depends(get_db)):
    sale = await db.get(Sale, sale_id)
    if sale is None:
        raise HTTPException(404, "sale not found")
    store = {k: await get_setting(db, f"receipt_{k}") for k in ("store_name", "address", "rfc", "footer")}
    store["store_name"] = store["store_name"] or await get_setting(db, "store_display_name")
    store["address"] = store["address"] or await get_setting(db, "store_address")
    return {"store": store, "sale": await sale_dict(db, sale)}


class VoidIn(BaseModel):
    reason: str | None = None


@router.post("/{sale_id}/void")
async def void(sale_id: int, body: VoidIn | None = None, db: AsyncSession = Depends(get_db),
               staff: StaffUser = Depends(require_staff)):
    sale = await db.get(Sale, sale_id)
    if sale is None:
        raise HTTPException(404, "sale not found")
    try:
        await svc.void_sale(db, sale, body.reason if body else None, staff.id, is_owner=staff.role == "owner")
    except (svc.SaleError, inventory.InventoryError) as exc:
        await db.rollback()
        raise HTTPException(409, str(exc))
    await db.commit()
    return await sale_dict(db, sale)


class ReturnLineIn(BaseModel):
    sale_line_id: int
    quantity: int = Field(..., ge=1)
    restock: bool = True


class ReturnIn(BaseModel):
    lines: list[ReturnLineIn] = Field(..., min_length=1)
    refund_method: str
    reason: str | None = None


@router.post("/{sale_id}/returns", status_code=201)
async def create_return(sale_id: int, body: ReturnIn, db: AsyncSession = Depends(get_db),
                        staff: StaffUser = Depends(require_staff)):
    sale = await db.get(Sale, sale_id)
    if sale is None:
        raise HTTPException(404, "sale not found")
    try:
        ret = await ret_svc.create_return(db, sale, [ret_svc.ReturnLineRequest(**l.model_dump()) for l in body.lines],
                                          body.refund_method, body.reason, staff.id, is_owner=staff.role == "owner")
    except (ret_svc.ReturnError, inventory.InventoryError) as exc:
        await db.rollback()
        raise HTTPException(409, str(exc))
    await db.commit()
    return await ret_svc.return_dict(db, ret)
