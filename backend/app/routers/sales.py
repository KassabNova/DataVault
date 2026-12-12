"""Sales API (E1 task 5). Staff routes; protection comes with E0 task 7."""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.sale import Sale
from app.models.sku import SaleLine, SalePayment
from app.services import inventory
from app.services import sales as svc
from app.settings_registry import get_setting

router = APIRouter(prefix="/api/v1/sales", tags=["sales"])


class LineIn(BaseModel):
    sku_id: int | None = None
    description: str | None = None
    category_id: str | None = None
    quantity: int = Field(1, ge=1)
    unit_shelf_cents: int | None = Field(None, ge=0)
    line_discount_cents: int = Field(0, ge=0)
    line_discount_bp: int | None = Field(None, ge=0, le=10000)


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


async def sale_dict(db: AsyncSession, s: Sale, with_lines: bool = True) -> dict:
    out = {
        "id": s.id, "number": s.number, "status": s.status, "shift_id": s.shift_id, "customer_id": s.customer_id,
        "order_id": s.order_id, "subtotal_cents": s.subtotal_cents, "discount_cents": s.discount_cents,
        "net_cents": s.net_cents, "tax_cents": s.tax_cents, "total_cents": s.total_cents,
        "change_cents": s.change_cents, "notes": s.notes,
        "created_at": s.created_at.isoformat() if s.created_at else None,
        "voided_at": s.voided_at.isoformat() if s.voided_at else None, "void_reason": s.void_reason,
    }
    if with_lines:
        lines = (await db.execute(select(SaleLine).where(SaleLine.sale_id == s.id).order_by(SaleLine.seq))).scalars()
        pays = (await db.execute(select(SalePayment).where(SalePayment.sale_id == s.id).order_by(SalePayment.id))).scalars()
        out["lines"] = [{k: getattr(l, k) for k in (
            "seq", "sku_id", "description", "category_id", "quantity", "unit_shelf_cents", "line_discount_cents",
            "ticket_discount_cents", "total_cents", "tax_rate_bp", "net_cents", "tax_cents", "card_id",
            "condition", "finish")} for l in lines]
        out["payments"] = [{k: getattr(p, k) for k in ("method", "amount_cents", "tendered_cents", "reference")} for p in pays]
        tax_by_rate: dict[int, dict] = {}
        for l in out["lines"]:
            b = tax_by_rate.setdefault(l["tax_rate_bp"], {"rate_bp": l["tax_rate_bp"], "net_cents": 0, "tax_cents": 0, "total_cents": 0})
            b["net_cents"] += l["net_cents"]
            b["tax_cents"] += l["tax_cents"]
            b["total_cents"] += l["total_cents"]
        out["tax_by_rate"] = sorted(tax_by_rate.values(), key=lambda b: b["rate_bp"])
    return out


@router.post("", status_code=201)
async def create_sale(body: SaleIn, db: AsyncSession = Depends(get_db)):
    try:
        sale = await svc.complete_sale(
            db, [svc.LineRequest(**l.model_dump()) for l in body.lines],
            [svc.PaymentRequest(**p.model_dump()) for p in body.payments],
            ticket_discount_cents=body.ticket_discount_cents, ticket_discount_bp=body.ticket_discount_bp,
            expected_total_cents=body.expected_total_cents, notes=body.notes)
    except svc.TotalMismatch as exc:
        await db.rollback()
        raise HTTPException(409, {"message": str(exc), "expected": exc.expected, "actual": exc.actual})
    except inventory.InsufficientStock as exc:
        await db.rollback()
        raise HTTPException(409, str(exc))
    except (svc.SaleError, inventory.InventoryError) as exc:
        await db.rollback()
        raise HTTPException(422, str(exc))
    await db.commit()
    return await sale_dict(db, sale)


@router.get("")
async def list_sales(day: date | None = None, status: str | None = None, page: int = Query(1, ge=1),
                     per_page: int = Query(50, ge=1, le=200), db: AsyncSession = Depends(get_db)):
    q = select(Sale)
    if day:
        start = datetime.combine(day, datetime.min.time())
        q = q.where(Sale.created_at >= start, Sale.created_at < start + timedelta(days=1))
    if status:
        q = q.where(Sale.status == status)
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = (await db.execute(q.order_by(Sale.id.desc()).offset((page - 1) * per_page).limit(per_page))).scalars()
    return {"total": total, "items": [await sale_dict(db, s, with_lines=False) for s in rows]}


@router.get("/reports/daily")
async def daily_report(day: date | None = None, db: AsyncSession = Depends(get_db)):
    day = day or date.today()
    start = datetime.combine(day, datetime.min.time())
    end = start + timedelta(days=1)
    done = select(Sale.id).where(Sale.created_at >= start, Sale.created_at < end, Sale.status == "completed")
    totals = (await db.execute(select(func.count(), func.coalesce(func.sum(Sale.total_cents), 0),
                                      func.coalesce(func.sum(Sale.tax_cents), 0)).where(Sale.id.in_(done)))).one()
    by_method = dict((await db.execute(select(SalePayment.method, func.sum(SalePayment.amount_cents))
                                       .where(SalePayment.sale_id.in_(done)).group_by(SalePayment.method))).all())
    by_category = dict((await db.execute(select(SaleLine.category_id, func.sum(SaleLine.total_cents))
                                         .where(SaleLine.sale_id.in_(done)).group_by(SaleLine.category_id))).all())
    voided = (await db.execute(select(func.count()).where(Sale.created_at >= start, Sale.created_at < end,
                                                          Sale.status == "voided"))).scalar_one()
    return {"date": day.isoformat(), "sales_count": totals[0], "total_cents": totals[1], "tax_cents": totals[2],
            "by_method_cents": by_method, "by_category_cents": by_category, "voided_count": voided}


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
    return {"store": store, "sale": await sale_dict(db, sale)}


class VoidIn(BaseModel):
    reason: str | None = None


@router.post("/{sale_id}/void")
async def void(sale_id: int, body: VoidIn | None = None, db: AsyncSession = Depends(get_db)):
    sale = await db.get(Sale, sale_id)
    if sale is None:
        raise HTTPException(404, "sale not found")
    try:
        await svc.void_sale(db, sale, body.reason if body else None)
    except (svc.SaleError, inventory.InventoryError) as exc:
        await db.rollback()
        raise HTTPException(409, str(exc))
    await db.commit()
    return await sale_dict(db, sale)
