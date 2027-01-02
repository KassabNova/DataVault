"""E23 sales analytics: channels and top sellers, dead stock, stock value, buylist turnover, customers, compare."""
from datetime import datetime, timedelta

from sqlalchemy import update

from app.models.sku import Sku
from app.services import analytics
from tests.test_tcgcsv import riftbound, snapshot  # noqa: F401
from tests.test_shifts_returns import pay, sell, sku


async def test_top_dead_stock_value_compare(client, anon, db):
    from app.models.game import Game
    db.add(Game(id="riftbound", name="Riftbound"))
    await db.commit()
    await client.post("/api/v1/shifts", json={"opening_cash_cents": 50000})
    box = await sku(client, category_id="sealed", name="Box", shelf_price_cents=23200, cost_cents=10000, quantity=5, game_id="riftbound")
    old = await sku(client, category_id="sealed", name="Vieja", shelf_price_cents=11600, cost_cents=5000, quantity=3, game_id="riftbound")
    coke = await sku(client, category_id="drink", name="Coca", shelf_price_cents=2500, quantity=5)
    await sell(client, [{"sku_id": box["id"], "quantity": 2}, {"sku_id": coke["id"]}], [pay(48900, "card")])
    # «Vieja» arrived 120 days ago and never sold; «Box» sold today
    await db.execute(update(Sku).where(Sku.id == old["id"]).values(created_at=datetime.utcnow() - timedelta(days=120)))
    await db.commit()

    top = (await client.get("/api/v1/admin/reports/analytics/top")).json()
    assert top["top_products"][0]["name"].startswith("Box") and top["top_products"][0]["units"] == 2
    assert top["channels"]["tienda"]["tickets"] == 1 and top["channels"]["en_linea"]["tickets"] == 0
    assert top["channels"]["tienda"]["total_cents"] == 48900
    csv_ = await client.get("/api/v1/admin/reports/analytics/top", params={"format": "csv"})
    assert csv_.headers["content-type"].startswith("text/csv") and "Box" in csv_.text and "464.00" in csv_.text

    dead = (await client.get("/api/v1/admin/reports/analytics/dead-stock", params={"days": 90})).json()
    assert [i["name"] for i in dead["items"]] == ["Vieja"] and dead["cost_cents"] == 15000 and dead["shelf_cents"] == 34800
    assert dead["items"][0]["last_sale"] is None and dead["items"][0]["days"] >= 119
    assert (await client.get("/api/v1/admin/reports/analytics/dead-stock", params={"days": 7})).status_code == 422

    assert await analytics.snapshot_stock_value(db) >= 2
    await db.commit()
    sv = (await client.get("/api/v1/admin/reports/analytics/stock-value")).json()
    assert sv["series"] and sv["total"]["cost_cents"] == 3 * 10000 + 3 * 5000     # 3 boxes left + 3 «Vieja»
    rf = next(r for r in sv["now"] if r["game_id"] == "riftbound")
    assert rf["units"] == 6 and rf["shelf_cents"] == 3 * 23200 + 3 * 11600
    assert rf["game_name"] == "Riftbound" and rf["category_name"] not in ("", "sealed")
    assert dead["items"][0]["game_name"] == "Riftbound" and top["top_products"][0]["category_name"] != "sealed"
    now_csv = await client.get("/api/v1/admin/reports/analytics/stock-value", params={"format": "csv-now"})
    assert "Riftbound" in now_csv.text and "game_id" not in now_csv.text

    cmp_ = (await client.get("/api/v1/admin/reports/analytics/compare")).json()
    assert cmp_["today"]["now"]["tickets"] == 1 and cmp_["today"]["before"]["tickets"] == 0
    cu = (await client.get("/api/v1/admin/reports/analytics/customers")).json()
    assert cu["anonymous"]["tickets"] == 1 and cu["with_account"]["customers"] == 0

    from app.services import accounts
    await accounts.create_staff(db, "Emp", "emp@s7.mx", "employee", password="clave-de-empleado")
    await db.commit()
    tok = (await accounts.login(db, "emp@s7.mx", "clave-de-empleado")).token
    await db.commit()
    assert (await anon.get("/api/v1/admin/reports/analytics/top", headers={"Authorization": f"Bearer {tok}"})).status_code == 403


async def test_buylist_turnover(riftbound, snapshot, tmp_path, client, db):  # noqa: F811
    from tests.test_tcgcsv import run_sync
    await run_sync(snapshot, tmp_path)
    card = "riftbound:ogn:001/298"
    await client.post("/api/v1/shifts", json={"opening_cash_cents": 100000})
    t = (await client.post("/api/v1/trade-ins", json={"lines": [{"card_id": card, "finish": "foil", "quantity": 2, "offer_cents": 1000}]})).json()
    done = (await client.post(f"/api/v1/trade-ins/{t['id']}/accept", json={"payout_method": "cash"})).json()
    sku_id = done["lines"][0]["sku_id"]
    await client.patch(f"/api/v1/skus/{sku_id}", json={"shelf_price_cents": 2320})
    await sell(client, [{"sku_id": sku_id}], [pay(2320)])
    r = (await client.get("/api/v1/admin/reports/analytics/buylist")).json()
    assert r["trade_ins"] == 1 and r["units_bought"] == 2 and r["units_sold_again"] == 1 and r["sold_pct"] == 50.0
    assert r["paid_by_method_cents"] == {"cash": 2000} and r["cost_cents"] == 1000 and r["profit_cents"] == 2000 - 1000
    assert r["avg_days_to_sell"] == 0

