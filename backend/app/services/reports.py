"""Sales reports (E1 R13): any range of store-local days.

Sales count on the day they were made and returns on the day they were made,
so a report never changes after the fact. Voided sales are left out.
Margin = net sales (before tax) − cost of what was sold, only over lines whose
cost is known; `margin.coverage_pct` says how much of the net that covers.
Returned units take back their net and, when restocked, their cost.
"""
from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.sale import Sale
from app.models.sku import SaleLine, SalePayment, SaleReturn, SaleReturnLine, SkuCategory
from app.store_time import day_bounds_utc, store_tz

MAX_DAYS = 366


class ReportError(ValueError):
    pass


def _bucket():
    return {"units": 0, "total_cents": 0, "net_cents": 0, "tax_cents": 0, "cost_cents": 0, "costed_net_cents": 0,
            "returned_units": 0, "returned_cents": 0}


def _finish(b: dict) -> dict:
    b["margin_cents"] = b["costed_net_cents"] - b["cost_cents"]
    b["margin_pct"] = round(100 * b["margin_cents"] / b["costed_net_cents"], 1) if b["costed_net_cents"] > 0 else None
    del b["costed_net_cents"]
    return b


def _local_day(dt) -> str:
    from datetime import timezone
    return dt.replace(tzinfo=timezone.utc).astimezone(store_tz()).date().isoformat()


async def _mp_fees(db, lo, hi) -> dict:
    """E19: online payments approved in the period and what Mercado Pago charged for them (GET /v1/payments fees).
    Counted on the payment date, even if the order is picked up later or was refunded (MP may keep the fee)."""
    from app.models.payment import Payment
    rows = (await db.execute(select(Payment).where(Payment.created_at >= lo, Payment.created_at < hi,
                                                   Payment.status.in_(("processed", "refunded"))))).scalars().all()
    return {"payments": len(rows), "paid_cents": sum(p.amount_cents for p in rows),
            "refunded_cents": sum(p.refunded_cents or 0 for p in rows),
            "fee_cents": sum(p.fee_cents or 0 for p in rows), "fee_unknown": sum(p.fee_cents is None for p in rows)}


async def sales_report(db: AsyncSession, start: date, end: date) -> dict:
    """`start` and `end` are inclusive store-local days."""
    if end < start:
        raise ReportError("la fecha final es anterior a la inicial")
    if (end - start).days >= MAX_DAYS:
        raise ReportError(f"el rango máximo es de {MAX_DAYS} días")
    lo, _ = day_bounds_utc(start)
    _, hi = day_bounds_utc(end)

    sales = (await db.execute(select(Sale).where(Sale.created_at >= lo, Sale.created_at < hi))).scalars().all()
    done = {s.id: s for s in sales if s.status == "completed"}
    lines = (await db.execute(select(SaleLine).where(SaleLine.sale_id.in_(done)))).scalars().all() if done else []
    pays = (await db.execute(select(SalePayment).where(SalePayment.sale_id.in_(done)))).scalars().all() if done else []
    rets = (await db.execute(select(SaleReturn).where(SaleReturn.created_at >= lo, SaleReturn.created_at < hi))).scalars().all()
    rlines = (await db.execute(select(SaleReturnLine, SaleLine).join(SaleLine, SaleLine.id == SaleReturnLine.sale_line_id)
                               .where(SaleReturnLine.return_id.in_([r.id for r in rets])))).all() if rets else []
    cat_names = dict((await db.execute(select(SkuCategory.id, SkuCategory.name))).all())

    total = _bucket()
    by_cat, by_game, by_rate = defaultdict(_bucket), defaultdict(_bucket), defaultdict(_bucket)
    days = {(start + timedelta(days=i)).isoformat(): {"sales_count": 0, "total_cents": 0, "returns_cents": 0}
            for i in range((end - start).days + 1)}
    for s in done.values():
        d = days[_local_day(s.created_at)]
        d["sales_count"] += 1
        d["total_cents"] += s.total_cents
    for ln in lines:
        cost = ln.unit_cost_cents * ln.quantity if ln.unit_cost_cents is not None else None
        for b in (total, by_cat[ln.category_id], by_game[ln.game_id or "none"], by_rate[ln.tax_rate_bp]):
            b["units"] += ln.quantity
            b["total_cents"] += ln.total_cents
            b["net_cents"] += ln.net_cents
            b["tax_cents"] += ln.tax_cents
            if cost is not None:
                b["cost_cents"] += cost
                b["costed_net_cents"] += ln.net_cents
    for rl, ln in rlines:
        cost_back = ln.unit_cost_cents * rl.quantity if ln.unit_cost_cents is not None and rl.restock else 0
        for b in (total, by_cat[ln.category_id], by_game[ln.game_id or "none"], by_rate[ln.tax_rate_bp]):
            b["returned_units"] += rl.quantity
            b["returned_cents"] += rl.total_cents
            b["net_cents"] -= rl.net_cents
            b["tax_cents"] -= rl.tax_cents
            if ln.unit_cost_cents is not None:
                b["cost_cents"] -= cost_back
                b["costed_net_cents"] -= rl.net_cents
    for r in rets:
        days[_local_day(r.created_at)]["returns_cents"] += r.refund_cents

    by_method: dict[str, int] = defaultdict(int)
    for p in pays:
        by_method[p.method] += p.amount_cents
    refunds_by_method: dict[str, int] = defaultdict(int)
    for r in rets:
        refunds_by_method[r.refund_method] += r.refund_cents

    gross = sum(s.total_cents for s in done.values())
    refunds = sum(r.refund_cents for r in rets)
    costed = total["costed_net_cents"]
    summary = _finish(dict(total))
    return {
        "from": start.isoformat(), "to": end.isoformat(),
        "sales_count": len(done), "voided_count": sum(1 for s in sales if s.status == "voided"),
        "gross_cents": gross, "discount_cents": sum(s.discount_cents for s in done.values()),
        "returns_count": len(rets), "returns_cents": refunds, "net_total_cents": gross - refunds,
        "net_before_tax_cents": summary["net_cents"], "tax_cents": summary["tax_cents"],
        "average_ticket_cents": gross // len(done) if done else 0,
        "margin": {"cost_cents": summary["cost_cents"], "margin_cents": summary["margin_cents"],
                   "margin_pct": summary["margin_pct"],
                   "coverage_pct": round(100 * costed / summary["net_cents"], 1) if summary["net_cents"] > 0 else None},
        "by_method_cents": dict(by_method), "refunds_by_method_cents": dict(refunds_by_method),
        "mercadopago": await _mp_fees(db, lo, hi),
        "tax_by_rate": [{"rate_bp": k, **{f: v[f] for f in ("total_cents", "net_cents", "tax_cents")}}
                        for k, v in sorted(by_rate.items())],
        "by_category": sorted(({"id": k, "name": cat_names.get(k, k), **_finish(v)} for k, v in by_cat.items()),
                              key=lambda x: -x["total_cents"]),
        "by_game": sorted(({"id": None if k == "none" else k, **_finish(v)} for k, v in by_game.items()),
                          key=lambda x: -x["total_cents"]),
        "by_day": [{"date": k, **v, "net_cents": v["total_cents"] - v["returns_cents"]} for k, v in days.items()],
    }


def report_csv(rep: dict) -> str:
    """One CSV with sections, readable in Excel/Sheets. Amounts in pesos."""
    peso = lambda c: f"{(c or 0) / 100:.2f}"  # noqa: E731
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Reporte de ventas", rep["from"], rep["to"]])
    w.writerow([])
    for k, label in (("sales_count", "Ventas"), ("gross_cents", "Ventas totales"), ("discount_cents", "Descuentos"),
                     ("returns_cents", "Devoluciones"), ("net_total_cents", "Neto"), ("net_before_tax_cents", "Neto sin IVA"),
                     ("tax_cents", "IVA"), ("voided_count", "Anuladas")):
        w.writerow([label, rep[k] if k.endswith("count") else peso(rep[k])])
    m = rep["margin"]
    w.writerow(["Costo de lo vendido", peso(m["cost_cents"])])
    w.writerow(["Margen", peso(m["margin_cents"]), f"{m['margin_pct']}%" if m["margin_pct"] is not None else ""])
    w.writerow([])
    w.writerow(["Forma de pago", "Cobrado", "Reembolsado"])
    for meth in sorted(set(rep["by_method_cents"]) | set(rep["refunds_by_method_cents"])):
        w.writerow([meth, peso(rep["by_method_cents"].get(meth)), peso(rep["refunds_by_method_cents"].get(meth))])
    w.writerow([])
    w.writerow(["Tasa IVA %", "Total", "Base", "IVA"])
    for t in rep["tax_by_rate"]:
        w.writerow([t["rate_bp"] / 100, peso(t["total_cents"]), peso(t["net_cents"]), peso(t["tax_cents"])])
    for title, rows in (("Categoría", rep["by_category"]), ("Juego", rep["by_game"])):
        w.writerow([])
        w.writerow([title, "Unidades", "Total", "Devuelto", "Neto sin IVA", "Costo", "Margen", "Margen %"])
        for r in rows:
            w.writerow([r.get("name") or r["id"] or "—", r["units"], peso(r["total_cents"]), peso(r["returned_cents"]),
                        peso(r["net_cents"]), peso(r["cost_cents"]), peso(r["margin_cents"]), r["margin_pct"] if r["margin_pct"] is not None else ""])
    w.writerow([])
    w.writerow(["Día", "Ventas", "Total", "Devoluciones", "Neto"])
    for d in rep["by_day"]:
        w.writerow([d["date"], d["sales_count"], peso(d["total_cents"]), peso(d["returns_cents"]), peso(d["net_cents"])])
    return buf.getvalue()
