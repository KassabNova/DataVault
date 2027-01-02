"""Sales reports (E1 R13). Owner only: they show cost and margin."""
from datetime import date, timedelta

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


# --- E23 sales analytics (owner) -----------------------------------------------------------------
from app.services import analytics  # noqa: E402


def _dates(start: date | None, end: date | None) -> tuple[date, date]:
    end = end or today()
    start = start or end - timedelta(days=29)
    if end < start or (end - start).days > 366:
        raise HTTPException(422, "rango inválido (máximo 366 días)")
    return start, end


def _csv(name: str, rows: list[dict], cols: list[str]) -> Response:
    return Response(analytics.to_csv(rows, cols), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})


@router.get("/analytics/top")
async def analytics_top(start: date | None = None, end: date | None = None, format: str = "json",
                        db: AsyncSession = Depends(get_db)):
    r = await analytics.channels_and_top(db, *_dates(start, end))
    if format == "csv":
        return _csv("mas-vendidos", r["top_products"] + r["top_cards"], ["name", "category_name", "game_name", "units", "total_cents", "margin_cents"])
    return r


@router.get("/analytics/dead-stock")
async def analytics_dead(days: int = 90, game: str | None = None, category: str | None = None, format: str = "json",
                         db: AsyncSession = Depends(get_db)):
    if days not in (30, 60, 90, 180, 365):
        raise HTTPException(422, "days: 30, 60, 90, 180 o 365")
    r = await analytics.dead_stock(db, days, game, category)
    if format == "csv":
        return _csv(f"sin-venta-{days}d", r["items"], ["code", "name", "category_name", "game_name", "quantity", "days", "last_sale", "cost_cents", "shelf_cents"])
    return r


@router.get("/analytics/stock-value")
async def analytics_stock(days: int = 90, game: str | None = None, format: str = "json", db: AsyncSession = Depends(get_db)):
    r = await analytics.stock_value(db, min(max(days, 7), 730), game)
    if format == "csv":
        return _csv("valor-inventario", r["series"], ["day", "units", "cost_cents", "shelf_cents"])
    if format == "csv-now":
        return _csv("inventario-por-juego", r["now"], ["game_name", "category_name", "units", "cost_cents", "uncosted_units", "shelf_cents"])
    return r


@router.get("/analytics/buylist")
async def analytics_buylist(start: date | None = None, end: date | None = None, db: AsyncSession = Depends(get_db)):
    return await analytics.buylist_turnover(db, *_dates(start, end))


@router.get("/analytics/customers")
async def analytics_customers(start: date | None = None, end: date | None = None, format: str = "json",
                              db: AsyncSession = Depends(get_db)):
    r = await analytics.customers(db, *_dates(start, end))
    if format == "csv":
        return _csv("clientes", r["top"], ["customer_id", "name", "tickets", "total_cents"])
    return r


@router.get("/analytics/compare")
async def analytics_compare(db: AsyncSession = Depends(get_db)):
    return await analytics.compare(db)
