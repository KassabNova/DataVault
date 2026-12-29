"""E1 R13: sales report over a range, with returns, margin and CSV."""
from datetime import datetime

from sqlalchemy import update

from app.models.sale import Sale
from app.models.sku import SaleReturn
from tests.test_shifts_returns import pay, sell, sku


async def _seed(client, db):
    await client.post("/api/v1/shifts", json={"opening_cash_cents": 50000})
    box = await sku(client, category_id="sealed", name="Box", shelf_price_cents=23200, cost_cents=10000, quantity=5,
                    game_id="riftbound")
    coke = await sku(client, category_id="drink", name="Coca", shelf_price_cents=2500, quantity=5)
    a = await sell(client, [{"sku_id": box["id"], "quantity": 2}, {"sku_id": coke["id"]}], [pay(48900, "card")])
    v = await sell(client, [{"sku_id": coke["id"]}], [pay(2500)])
    await client.post(f"/api/v1/sales/{v['id']}/void", json={"reason": "error"})
    line = next(l for l in a["lines"] if l["sku_id"] == box["id"])
    r = await client.post(f"/api/v1/sales/{a['id']}/returns",
                          json={"lines": [{"sale_line_id": line["id"], "quantity": 1}], "refund_method": "cash"})
    assert r.status_code == 201, r.text
    return a, line


async def test_report_totals_returns_margin(client, db):
    a, line = await _seed(client, db)
    rep = (await client.get("/api/v1/admin/reports/sales")).json()
    assert rep["sales_count"] == 1 and rep["voided_count"] == 1
    assert rep["gross_cents"] == 48900 and rep["returns_count"] == 1 and rep["returns_cents"] == 23200
    assert rep["net_total_cents"] == 25700
    assert rep["by_method_cents"] == {"card": 48900} and rep["refunds_by_method_cents"] == {"cash": 23200}
    cats = {c["id"]: c for c in rep["by_category"]}
    sealed = cats["sealed"]
    assert sealed["units"] == 2 and sealed["returned_units"] == 1 and sealed["net_cents"] == 20000
    assert sealed["cost_cents"] == 10000 and sealed["margin_cents"] == 10000 and sealed["margin_pct"] == 50.0
    assert cats["drink"]["margin_pct"] is None  # no cost known
    games = {g["id"]: g for g in rep["by_game"]}
    assert games["riftbound"]["total_cents"] == 46400 and games[None]["total_cents"] == 2500
    assert sum(t["tax_cents"] for t in rep["tax_by_rate"]) == rep["tax_cents"]
    assert rep["margin"]["margin_cents"] == 10000 and 0 < rep["margin"]["coverage_pct"] < 100
    assert len(rep["by_day"]) == 1 and rep["by_day"][0]["net_cents"] == 25700


async def test_range_uses_each_records_own_day_and_csv(client, db):
    a, _ = await _seed(client, db)
    await db.execute(update(Sale).where(Sale.id == a["id"]).values(created_at=datetime(2026, 12, 10, 18)))
    await db.execute(update(SaleReturn).values(created_at=datetime(2026, 12, 12, 18)))
    await db.commit()
    rep = (await client.get("/api/v1/admin/reports/sales", params={"start": "2026-12-10", "end": "2026-12-12"})).json()
    assert [d["total_cents"] for d in rep["by_day"]] == [48900, 0, 0]
    assert [d["returns_cents"] for d in rep["by_day"]] == [0, 0, 23200]
    only_return = (await client.get("/api/v1/admin/reports/sales", params={"start": "2026-12-12", "end": "2026-12-12"})).json()
    assert only_return["sales_count"] == 0 and only_return["returns_cents"] == 23200
    r = await client.get("/api/v1/admin/reports/sales.csv", params={"start": "2026-12-10", "end": "2026-12-12"})
    assert r.status_code == 200 and "ventas_2026-12-10_2026-12-12.csv" in r.headers["content-disposition"]
    body = r.text.lstrip("\ufeff")
    assert body.startswith("Reporte de ventas,2026-12-10,2026-12-12") and "Ventas totales,489.00" in body
    bad = await client.get("/api/v1/admin/reports/sales", params={"start": "2026-12-12", "end": "2026-12-10"})
    assert bad.status_code == 422


async def test_reports_are_owner_only(anon, db):
    from app.services import accounts
    await accounts.create_staff(db, "E", "emp@s7.mx", "employee", password="clave-larga-123")
    await db.commit()
    tok = (await anon.post("/api/v1/public/auth/login", json={"email": "emp@s7.mx", "password": "clave-larga-123"})).json()["token"]
    assert (await anon.get("/api/v1/admin/reports/sales", headers={"Authorization": f"Bearer {tok}"})).status_code == 403
