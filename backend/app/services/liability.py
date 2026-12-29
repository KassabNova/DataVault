"""What the store owes in store credit and points (E2 R10). Points are valued
at $1 each. Months are store-local calendar months."""
from __future__ import annotations

import csv
import io
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.customer import Customer, LedgerEntry
from app.store_time import day_bounds_utc


async def totals(db: AsyncSession) -> dict:
    out = {}
    for account, col in (("credit", Customer.credit_balance_cents), ("points", Customer.points_balance_cents)):
        total, holders = (await db.execute(select(func.coalesce(func.sum(col), 0), func.count()).where(col > 0))).one()
        negative = (await db.execute(select(func.coalesce(func.sum(col), 0)).where(col < 0))).scalar_one()
        out[account] = {"outstanding_cents": total, "customers": holders, "negative_cents": negative}
    out["total_cents"] = out["credit"]["outstanding_cents"] + out["points"]["outstanding_cents"]
    return out


def month_bounds(month: str) -> tuple:
    y, m = (int(x) for x in month.split("-"))
    start = date(y, m, 1)
    nxt = date(y + (m == 12), m % 12 + 1, 1)
    return day_bounds_utc(start)[0], day_bounds_utc(nxt)[0]


async def rollforward(db: AsyncSession, month: str) -> dict:
    lo, hi = month_bounds(month)
    out = {"month": month}
    for account in ("credit", "points"):
        opening = (await db.execute(select(func.coalesce(func.sum(LedgerEntry.delta_cents), 0)).where(
            LedgerEntry.account == account, LedgerEntry.created_at < lo))).scalar_one()
        rows = (await db.execute(select(LedgerEntry.reason, func.sum(LedgerEntry.delta_cents)).where(
            LedgerEntry.account == account, LedgerEntry.created_at >= lo, LedgerEntry.created_at < hi)
            .group_by(LedgerEntry.reason))).all()
        by = {r: v for r, v in rows}
        adjustments = by.pop("adjustment", 0) + by.pop("migration", 0)
        issued = {r: v for r, v in by.items() if v > 0}
        used = {r: v for r, v in by.items() if v < 0}
        closing = opening + adjustments + sum(issued.values()) + sum(used.values())
        out[account] = {"opening_cents": opening, "issued": issued, "used": used, "adjustments_cents": adjustments,
                        "closing_cents": closing}
    return out


def rollforward_csv(rep: dict, labels: dict[str, str]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    peso = lambda c: f"{c / 100:.2f}"  # noqa: E731
    w.writerow(["Pasivo de lealtad", rep["month"]])
    for account, title in (("credit", "Crédito de tienda (pesos)"), ("points", "Puntos (1 punto = $1)")):
        a = rep[account]
        w.writerow([])
        w.writerow([title])
        w.writerow(["Saldo inicial", peso(a["opening_cents"])])
        for r, v in sorted(a["issued"].items()):
            w.writerow([f"Emitido: {labels.get(r, r)}", peso(v)])
        for r, v in sorted(a["used"].items()):
            w.writerow([f"Usado: {labels.get(r, r)}", peso(v)])
        w.writerow(["Ajustes", peso(a["adjustments_cents"])])
        w.writerow(["Saldo final", peso(a["closing_cents"])])
    return buf.getvalue()
