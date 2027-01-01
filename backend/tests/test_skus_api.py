"""E1 task 4: SKU API."""
import pytest

from tests.test_tcgcsv import riftbound, run_sync, snapshot  # noqa: F401


@pytest.fixture
async def synced(riftbound, snapshot, tmp_path):  # noqa: F811
    await run_sync(snapshot, tmp_path)


async def post(client, **body):
    return await client.post("/api/v1/skus", json=body)


async def test_create_single_from_card(synced, client):
    r = await post(client, source="card", card_id="riftbound:ogn:001/298", condition="lp", finish="foil",
                   quantity=3, cost_cents=500, shelf_price_cents=2500)
    assert r.status_code == 201
    s = r.json()
    assert s["code"].startswith("CA-RB-") and s["category_id"] == "single"
    assert s["name"] == "Blazing Scorcher · OGN 001/298 · LP · EN · Foil"
    assert (s["quantity"], s["sellable"], s["cost_cents"], s["shelf_price_cents"]) == (3, 3, 500, 2500)
    assert (s["net_price_cents"], s["tax_cents"]) == (2155, 345)
    assert s["image_url"].endswith("_200w.jpg")
    dup = await post(client, source="card", card_id="riftbound:ogn:001/298", condition="LP", finish="foil")
    assert dup.status_code == 409 and dup.json()["detail"]["sku_id"] == s["id"]


async def test_create_sealed_from_catalog_with_net_price(synced, client):
    r = await post(client, source="catalog_product", catalog_product_id="tcg:635368", net_price_cents=189655, quantity=2)
    s = r.json()
    assert r.status_code == 201 and s["category_id"] == "sealed" and s["name"] == "Origins - Booster Display"
    assert s["shelf_price_cents"] == 220000 and s["catalog_product_id"] == "tcg:635368"
    again = await post(client, source="catalog_product", catalog_product_id="tcg:635368", net_price_cents=189655)
    assert again.status_code == 409 and again.json()["detail"]["sku_id"] == s["id"]   # no accidental duplicates


async def test_create_drink_from_scratch_with_included_tax(client):
    r = await post(client, category_id="drink", name="Coca-Cola 600 ml", shelf_price_cents=2500,
                   barcodes=["7501055300075"], quantity=24, quick_button=True)
    s = r.json()
    assert s["tax"]["id"] == "iva16_incl" and (s["net_price_cents"], s["tax_cents"]) == (2155, 345)
    assert s["barcodes"] == ["7501055300075"] and s["quick_button"]
    bad = await post(client, category_id="drink", name="X", net_price_cents=100)
    assert bad.status_code == 422  # pre-tax price makes no sense for tax-included categories


async def test_untracked_service_and_validation(client):
    s = (await post(client, category_id="service", name="Sleeving", shelf_price_cents=1000)).json()
    assert s["tracked"] is False and s["sellable"] is None
    assert (await post(client, category_id="service", name="X", quantity=1)).status_code == 422
    assert (await post(client, category_id="single", name="X")).status_code == 422
    assert (await post(client, category_id="nope", name="X")).status_code == 422
    assert (await post(client, source="card", card_id="missing")).status_code == 422


async def test_lookup_by_barcode_and_code(client):
    s = (await post(client, category_id="snack", name="Takis", shelf_price_cents=1800, barcodes=["757528"])).json()
    assert (await client.get("/api/v1/skus/lookup", params={"code": "757528"})).json()["id"] == s["id"]
    assert (await client.get("/api/v1/skus/lookup", params={"code": s["code"].lower()})).json()["id"] == s["id"]
    assert (await client.get("/api/v1/skus/lookup", params={"code": "000"})).status_code == 404
    other = await post(client, category_id="snack", name="Other", barcodes=["757528"])
    assert other.status_code == 422  # barcode already used


async def test_receive_adjust_and_movements(client):
    s = (await post(client, category_id="accessory", name="Sleeves", quantity=10, cost_cents=4000)).json()
    r = (await client.post(f"/api/v1/skus/{s['id']}/receive", json={"quantity": 10, "unit_cost_cents": 5000})).json()
    assert (r["quantity"], r["cost_cents"]) == (20, 4500)
    a = await client.post(f"/api/v1/skus/{s['id']}/adjust", json={"delta": -2, "reason": "adjust_damaged", "note": "torn"})
    assert a.json()["quantity"] == 18
    assert (await client.post(f"/api/v1/skus/{s['id']}/adjust", json={"delta": -50, "reason": "adjust_lost"})).status_code == 409
    assert (await client.post(f"/api/v1/skus/{s['id']}/adjust", json={"delta": -1, "reason": "sale"})).status_code == 422
    d = (await client.get(f"/api/v1/skus/{s['id']}")).json()
    assert [m["reason"] for m in d["movements"]] == ["adjust_damaged", "receive", "receive"]


async def test_update_and_list_filters(client):
    s = (await post(client, category_id="board_game", name="Catan", quantity=1, low_stock_threshold=2,
                    shelf_price_cents=120000)).json()
    await post(client, category_id="drink", name="Agua", quantity=0)
    u = await client.patch(f"/api/v1/skus/{s['id']}", json={"net_price_cents": 100000, "barcodes": ["123"]})
    assert u.json()["shelf_price_cents"] == 116000 and u.json()["barcodes"] == ["123"]
    assert (await client.patch(f"/api/v1/skus/{s['id']}", json={"quantity": 99})).status_code == 422
    low = (await client.get("/api/v1/skus", params={"low_stock": True})).json()
    assert [i["name"] for i in low["items"]] == ["Catan"]
    stocked = (await client.get("/api/v1/skus", params={"in_stock": True})).json()
    assert {i["name"] for i in stocked["items"]} == {"Catan"}
    assert (await client.get("/api/v1/skus", params={"q": "cat"})).json()["total"] == 1


async def test_pos_search_returns_stock_and_catalog_cards(synced, client):
    await post(client, source="card", card_id="riftbound:ogn:001/298", quantity=1, shelf_price_cents=500)
    r = (await client.get("/api/v1/skus/search", params={"q": "Blazing"})).json()
    assert [s["name"] for s in r["skus"]] == ["Blazing Scorcher · OGN 001/298 · NM · EN"]
    card = next(c for c in r["cards"] if c["id"] == "riftbound:ogn:001/298")
    assert card["sku_ids"] == [r["skus"][0]["id"]] and card["prices"]


async def test_price_suggestion(synced, client):
    s = (await post(client, source="card", card_id="riftbound:ogn:001/298", finish="foil")).json()
    p = (await client.get(f"/api/v1/skus/{s['id']}/price-suggestion")).json()
    assert p["available"] and p["shelf_price_cents"] % 500 == 0 and p["shelf_price_cents"] >= 500
    assert p["markup_bp"] == 1000 and p["markup_source"] == "config" and p["tax"]["rate_bp"] == 1600
    plain = (await post(client, category_id="accessory", name="Dice")).json()
    assert (await client.get(f"/api/v1/skus/{plain['id']}/price-suggestion")).json()["available"] is False


async def test_tax_and_category_settings(client):
    taxes = {t["id"]: t for t in (await client.get("/api/v1/tax-categories")).json()}
    assert taxes["iva16"]["rate_bp"] == 1600
    r = await client.patch("/api/v1/sku-categories/snack", json={"default_tax_category_id": "tasa0"})
    assert r.json()["default_tax_category_id"] == "tasa0"
    s = (await post(client, category_id="snack", name="Fruta", shelf_price_cents=1000)).json()
    assert s["tax_cents"] == 0
    assert (await client.patch("/api/v1/sku-categories/snack", json={"default_tax_category_id": "x"})).status_code == 422


async def test_dashboard_lists_low_stock(client):
    r = await client.post("/api/v1/skus", json={"category_id": "drink", "name": "Calpis", "shelf_price_cents": 3500,
                                                 "quantity": 2, "low_stock_threshold": 5})
    await client.post("/api/v1/skus", json={"category_id": "drink", "name": "Agua", "shelf_price_cents": 1500,
                                            "quantity": 20, "low_stock_threshold": 5})
    d = (await client.get("/api/v1/dashboard")).json()["inventory"]
    assert d["low_stock_count"] == 1 and [x["name"] for x in d["low_stock"]] == ["Calpis"]
    assert d["low_stock"][0]["id"] == r.json()["id"]


async def test_owner_deletes_mistaken_sku_but_not_one_with_history(client, anon, db):
    from sqlalchemy import text
    from app.services import accounts
    dup = (await post(client, category_id="sealed", name="Caja duplicada", shelf_price_cents=100000, barcodes=["0001"], quantity=3)).json()
    keep = (await post(client, category_id="sealed", name="Caja con historial", shelf_price_cents=100000)).json()
    await accounts.create_staff(db, "Luis", "luis@s7.mx", "employee", password="clave-de-empleado")
    await db.commit()
    emp = (await accounts.login(db, "luis@s7.mx", "clave-de-empleado")).token
    await db.commit()
    assert (await anon.delete(f"/api/v1/admin/skus/{dup['id']}", headers={"Authorization": f"Bearer {emp}"})).status_code == 403
    r = await client.delete(f"/api/v1/admin/skus/{dup['id']}")
    assert r.status_code == 200 and r.json()["code"] == dup["code"]
    assert (await client.get(f"/api/v1/skus/{dup['id']}")).status_code == 404
    assert (await db.execute(text("SELECT COUNT(*) FROM sku_barcode WHERE barcode='0001'"))).scalar() == 0
    log = (await db.execute(text("SELECT changes FROM audit_log WHERE entity_type='sku' AND action='delete'"))).scalar()
    assert "Caja duplicada" in log
    ev = (await client.post("/api/v1/events", json={"title": "x", "starts_at": "2027-03-01T20:00:00"})).json()
    await db.execute(text("UPDATE event SET entry_sku_id=:s WHERE id=:e"), {"s": keep["id"], "e": ev["id"]})
    await db.commit()
    r = await client.delete(f"/api/v1/admin/skus/{keep['id']}")
    assert r.status_code == 409 and "eventos" in r.json()["detail"] and "desactívalo" in r.json()["detail"]



async def test_price_breakdown_per_item_markup_cost_basis_and_category_rule(client, db):
    from app.models.catalog import CatalogProduct, CurrentPrice
    from datetime import datetime
    db.add(CatalogProduct(id="tcg:1", tcgplayer_id=1, game_id="mtg", name="Commander deck", product_type="sealed"))
    db.add(CurrentPrice(subject_type="product", subject_id="tcg:1", finish="none", source="tcgcsv", market_cents=10000,
                        low_cents=9000, mid_cents=11000, currency="USD", fetched_at=datetime.utcnow()))
    await db.commit()
    await client.patch("/api/v1/admin/settings/usd_to_mxn", json={"value": "20"})
    await client.patch("/api/v1/admin/settings/price_rounding", json={"value": "none"})
    await client.post("/api/v1/pricing/rules", json={"game_id": "mtg", "sell_multiplier_bp": 11500})
    s = (await post(client, source="catalog_product", catalog_product_id="tcg:1", shelf_price_cents=100000, cost_cents=150000)).json()
    p = (await client.get(f"/api/v1/skus/{s['id']}/price-suggestion")).json()
    # US$100 × 20 = $2,000 × 1.15 = $2,300 + IVA = $2,668
    assert (p["basis"], p["base_mxn_cents"], p["markup_bp"], p["shelf_price_cents"]) == ("market", 200000, 1500, 266800)
    # a sealed-only rule beats the game rule for this product
    await client.post("/api/v1/pricing/rules", json={"game_id": "mtg", "category_id": "sealed", "sell_multiplier_bp": 10000})
    assert (await client.get(f"/api/v1/skus/{s['id']}/price-suggestion")).json()["shelf_price_cents"] == 232000
    # preview cost basis at 0 % (bought at retail): $1,500 net + IVA = $1,740
    p = (await client.get(f"/api/v1/skus/{s['id']}/price-suggestion", params={"basis": "cost", "markup_bp": 0})).json()
    assert (p["basis"], p["markup_source"], p["shelf_price_cents"]) == ("cost", "item", 174000)
    # save the item's own choice; it's used from then on, tax override included
    r = await client.patch(f"/api/v1/skus/{s['id']}", json={"price_basis": "cost", "markup_bp": 2000, "tax_category_id": "tasa0"})
    assert r.status_code == 200 and r.json()["markup_bp"] == 2000
    p = (await client.get(f"/api/v1/skus/{s['id']}/price-suggestion")).json()
    assert (p["shelf_price_cents"], p["tax"]["id"]) == (180000, "tasa0")
    assert (await client.get(f"/api/v1/skus/{s['id']}/price-suggestion", params={"use_config": True})).json()["markup_bp"] == 3000
    assert (await client.patch(f"/api/v1/skus/{s['id']}", json={"markup_bp": "x"})).status_code == 422
    # the card rule for singles isn't affected by the sealed rule
    pv = (await client.post("/api/v1/skus/price-preview", json={"category_id": "sealed", "catalog_product_id": "tcg:1", "markup_bp": 500})).json()
    assert pv["shelf_price_cents"] == 243600 and pv["markup_source"] == "item"


async def test_price_check_flags_moves_past_threshold(client, db):
    from app.models.catalog import CatalogProduct, CurrentPrice
    from datetime import datetime
    for i, usd in ((11, 10000), (12, 10000), (13, 10000)):
        db.add(CatalogProduct(id=f"tcg:{i}", tcgplayer_id=i, game_id="mtg", name=f"P{i}", product_type="sealed"))
        db.add(CurrentPrice(subject_type="product", subject_id=f"tcg:{i}", finish="none", source="tcgcsv", market_cents=usd,
                            currency="USD", fetched_at=datetime.utcnow()))
    await db.commit()
    for k, v in (("usd_to_mxn", "20"), ("price_rounding", "none")):
        await client.patch(f"/api/v1/admin/settings/{k}", json={"value": v})
    # suggested = 100 × 20 × 1.10 × 1.16 = $2,552
    ok = (await post(client, source="catalog_product", catalog_product_id="tcg:11", shelf_price_cents=250000)).json()   # +2 %
    low = (await post(client, source="catalog_product", catalog_product_id="tcg:12", shelf_price_cents=200000)).json()  # market +27.6 %
    high = (await post(client, source="catalog_product", catalog_product_id="tcg:13", shelf_price_cents=300000)).json()  # −14.9 %
    plain = (await post(client, category_id="accessory", name="Dados", shelf_price_cents=5000)).json()
    r = (await client.post("/api/v1/skus/price-check", json={"sku_ids": [ok["id"], low["id"], high["id"], plain["id"]]})).json()
    by = {x["id"]: x for x in r["rows"]}
    assert r["alert_pct"] == 10 and by[ok["id"]]["flag"] is None and by[ok["id"]]["suggested_cents"] == 255200
    assert (by[low["id"]]["flag"], by[low["id"]]["diff_pct"]) == ("up", 27.6)
    assert (by[high["id"]]["flag"], by[high["id"]]["diff_pct"]) == ("down", -14.9)
    assert by[plain["id"]]["available"] is False and by[plain["id"]]["flag"] is None
    await client.patch("/api/v1/admin/settings/price_alert_pct", json={"value": 30})
    r = (await client.post("/api/v1/skus/price-check", json={"sku_ids": [low["id"]]})).json()
    assert r["rows"][0]["flag"] is None


async def test_nightly_price_check_feeds_dashboard_and_clears_on_update(client, db):
    from app.models.catalog import CatalogProduct, CurrentPrice
    from app.services import price_check
    from datetime import datetime
    for i in (21, 22):
        db.add(CatalogProduct(id=f"tcg:{i}", tcgplayer_id=i, game_id="mtg", name=f"P{i}", product_type="sealed"))
        db.add(CurrentPrice(subject_type="product", subject_id=f"tcg:{i}", finish="none", source="tcgcsv", market_cents=10000,
                            currency="USD", fetched_at=datetime.utcnow()))
    await db.commit()
    for k, v in (("usd_to_mxn", "20"), ("price_rounding", "none")):
        await client.patch(f"/api/v1/admin/settings/{k}", json={"value": v})
    low = (await post(client, source="catalog_product", catalog_product_id="tcg:21", shelf_price_cents=200000, quantity=1)).json()
    ok = (await post(client, source="catalog_product", catalog_product_id="tcg:22", shelf_price_cents=255000, quantity=1)).json()
    out_of_stock = (await post(client, category_id="accessory", name="Fundas", shelf_price_cents=1000)).json()
    counts = await price_check.run_nightly(db)
    await db.commit()
    assert counts["up"] == 1 and counts["down"] == 0
    d = (await client.get("/api/v1/dashboard")).json()["prices"]
    assert d["count"] == 1 and d["top"][0]["id"] == low["id"] and d["top"][0]["diff_pct"] == 27.6 and d["checked_at"]
    assert ok["id"] and out_of_stock["id"]
    # pricing it at the suggestion takes it off the Dashboard right away; the product can still be deleted
    await client.patch(f"/api/v1/skus/{low['id']}", json={"shelf_price_cents": 255200})
    assert (await client.get("/api/v1/dashboard")).json()["prices"]["count"] == 0
    await client.patch(f"/api/v1/skus/{low['id']}", json={"shelf_price_cents": 100000})
    assert (await client.get("/api/v1/dashboard")).json()["prices"]["count"] == 1
    assert (await client.delete(f"/api/v1/admin/skus/{low['id']}")).status_code == 200



async def test_create_keeps_per_item_pricing(client):
    s = (await post(client, category_id="accessory", name="Tapete", shelf_price_cents=50000, price_basis="cost", markup_bp=0)).json()
    assert (s["price_basis"], s["markup_bp"]) == ("cost", 0)


async def test_dashboard_inventory_breakdown(client):
    await post(client, category_id="sealed", name="Caja", shelf_price_cents=200000, quantity=2, cost_cents=150000)
    await post(client, category_id="accessory", name="Micas", shelf_price_cents=10000, quantity=5)
    inv = (await client.get("/api/v1/dashboard")).json()["inventory"]
    b = inv["breakdown"]
    assert b["sealed"] == {"skus": 1, "units": 2, "value_cents": 400000, "cost_cents": 300000}
    assert b["other"]["units"] == 5 and b["singles"]["units"] == 0
    assert inv["estimated_value_cents"] == 450000


async def test_product_photo_upload_is_public_and_validated(client, anon, tmp_path, monkeypatch):
    import io
    from app.config import settings
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    s = (await post(client, category_id="printed_3d", name="Inserto", shelf_price_cents=30000)).json()
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    assert (await anon.post(f"/api/v1/skus/{s['id']}/image", files={"image": ("a.png", io.BytesIO(png), "image/png")})).status_code == 401
    bad = await client.post(f"/api/v1/skus/{s['id']}/image", files={"image": ("a.png", io.BytesIO(b"<html>"), "image/png")})
    assert bad.status_code == 415
    r = (await client.post(f"/api/v1/skus/{s['id']}/image", files={"image": ("a.png", io.BytesIO(png), "image/png")})).json()
    assert r["image_url"].startswith("/api/v1/public/shop/images/")
    got = await anon.get(r["image_url"])
    assert got.status_code == 200 and got.content == png and got.headers["content-type"] == "image/png"
    assert (await anon.get("/api/v1/public/shop/images/..%2Fstore.db")).status_code == 404


async def test_repricing_page_accept_dismiss_and_min_amount(client, db):
    """E4 task 12: review, accept one / several (audited), skip if changed by hand, dismiss, $ threshold."""
    from datetime import datetime
    from app.models.audit import AuditLog
    from app.models.catalog import CatalogProduct, CurrentPrice
    from app.services import price_check
    from sqlalchemy import select
    for i, usd in ((31, 10000), (32, 10000), (33, 10000), (34, 30)):
        db.add(CatalogProduct(id=f"tcg:{i}", tcgplayer_id=i, game_id="mtg", name=f"R{i}", product_type="sealed"))
        db.add(CurrentPrice(subject_type="product", subject_id=f"tcg:{i}", finish="none", source="tcgcsv", market_cents=usd,
                            prev_market_cents=usd * 8 // 10, currency="USD", fetched_at=datetime.utcnow()))
    await db.commit()
    for k, v in (("usd_to_mxn", "20"), ("price_rounding", "none"), ("price_floor_cents", 0)):
        await client.patch(f"/api/v1/admin/settings/{k}", json={"value": v})
    a = (await post(client, source="catalog_product", catalog_product_id="tcg:31", shelf_price_cents=200000, quantity=1)).json()
    b = (await post(client, source="catalog_product", catalog_product_id="tcg:32", shelf_price_cents=300000, quantity=1)).json()
    c = (await post(client, source="catalog_product", catalog_product_id="tcg:33", shelf_price_cents=200000, quantity=1)).json()
    tiny = (await post(client, source="catalog_product", catalog_product_id="tcg:34", shelf_price_cents=500, quantity=1)).json()
    await price_check.run_nightly(db)          # tiny: suggested $7.66 vs $5 is +53 % but only $2.66: not listed
    await db.commit()
    r = (await client.get("/api/v1/skus/repricing")).json()
    by = {x["id"]: x for x in r["rows"]}
    assert set(by) == {a["id"], b["id"], c["id"]} and tiny["id"] not in by and r["alert_min_cents"] == 1000
    assert by[a["id"]]["suggested_cents"] == 255200 and by[a["id"]]["flag"] == "up" and by[a["id"]]["market_change_pct"] == 25.0
    assert by[b["id"]]["flag"] == "down" and [x["id"] for x in (await client.get("/api/v1/skus/repricing", params={"flag": "down"})).json()["rows"]] == [b["id"]]
    await client.patch(f"/api/v1/skus/{c['id']}", json={"shelf_price_cents": 210000})   # edited by hand: its row is refreshed
    assert {x["id"]: x for x in (await client.get("/api/v1/skus/repricing")).json()["rows"]}[c["id"]]["current_cents"] == 210000
    out = (await client.post("/api/v1/skus/repricing/accept", json={"sku_ids": [a["id"], c["id"], 999999]})).json()
    assert out == {"updated": 2, "skipped": 1}
    assert (await client.get(f"/api/v1/skus/{a['id']}")).json()["shelf_price_cents"] == 255200
    log = (await db.execute(select(AuditLog).where(AuditLog.entity_type == "sku", AuditLog.entity_id == a["id"],
                                                   AuditLog.action == "reprice"))).scalars().all()
    assert len(log) == 1 and "300000" not in (log[0].changes or "") and "255200" in (log[0].changes or "")
    assert (await client.post("/api/v1/skus/repricing/dismiss", json={"sku_ids": [b["id"]]})).json() == {"dismissed": 1}
    assert b["id"] not in {x["id"] for x in (await client.get("/api/v1/skus/repricing")).json()["rows"]}
    assert (await client.get(f"/api/v1/skus/{b['id']}")).json()["shelf_price_cents"] == 300000      # dismiss changes nothing


async def test_readable_codes_per_prefix(client, db):
    from app.catalog.sku_codes import next_code, prefix
    from app.services.skus import lookup
    assert prefix("single", "mtg") == "CA-MTG" and prefix("sealed", "mtg") == "SE-MTG" and prefix("sealed", None) == "SE" and prefix("drink", None) == "BE"
    assert prefix("single", "nuevo") == "CA-NUE" and prefix("rara", None) == "OT"
    a = (await post(client, category_id="drink", name="Agua", shelf_price_cents=2000)).json()
    b = (await post(client, category_id="drink", name="Refresco", shelf_price_cents=3000)).json()
    c = (await post(client, category_id="board_game", name="Catan", shelf_price_cents=90000)).json()
    assert a["code"] == "BE-000001" and b["code"] == "BE-000002" and c["code"] == "JM-000001"
    assert await next_code(db, "drink", None) == "BE-000003"
    assert (await lookup(db, "be-000001")).id == a["id"]
