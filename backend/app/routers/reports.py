"""Sales reports (E1 R13). Owner only: they show cost and margin."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services import reports as svc
from app.store_time import today

router = APIRouter(prefix="/api/v1/admin/reports", tags=["reports"])


async def _report(db, start: date | None, end: date | None) -> dict:
    end = end or today()
    try:
        return await svc.sales_report(db, start or end, end)
    except svc.ReportError as exc:
        raise HTTPException(422, str(exc))


@router.get("/sales")
async def sales(start: date | None = None, end: date | None = None, db: AsyncSession = Depends(get_db)):
    """Inclusive store-local days; both default to today."""
    return await _report(db, start, end)


@router.get("/sales.csv")
async def sales_csv(start: date | None = None, end: date | None = None, db: AsyncSession = Depends(get_db)):
    rep = await _report(db, start, end)
    name = f"ventas_{rep['from']}_{rep['to']}.csv"
    # BOM so Excel opens the accents correctly.
    return Response("\ufeff" + svc.report_csv(rep), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/liability")
async def liability(db: AsyncSession = Depends(get_db)):
    from app.services import liability as lia
    return await lia.totals(db)


def _month(month: str | None) -> str:
    import re
    m = month or today().strftime("%Y-%m")
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", m):
        raise HTTPException(422, "mes inválido; usa AAAA-MM")
    return m


@router.get("/liability/rollforward")
async def liability_rollforward(month: str | None = None, db: AsyncSession = Depends(get_db)):
    from app.services import liability as lia
    return await lia.rollforward(db, _month(month))


@router.get("/liability/rollforward.csv")
async def liability_rollforward_csv(month: str | None = None, db: AsyncSession = Depends(get_db)):
    from app.routers.customers import REASON_LABEL
    from app.services import liability as lia
    rep = await lia.rollforward(db, _month(month))
    return Response("\ufeff" + lia.rollforward_csv(rep, REASON_LABEL), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="pasivo-lealtad-{rep["month"]}.csv"'})
