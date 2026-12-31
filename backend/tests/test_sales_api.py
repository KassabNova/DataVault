"""E1 task 5: sales API, void, switch-over and rewired routes."""
import pytest
from alembic import command
from sqlalchemy import create_engine, inspect, text

from tests.conftest import alembic_config
from tests.test_tcgcsv import riftbound, run_sync, snapshot  # noqa: F401


async def sku(client, **body):
    r = await client.post("/api/v1/skus", json=body)
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture
async def shift(client):
    r = await client.post("/api/v1/shifts", json={"opening_cash_cents": 50000})
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture
async def stock(client, shift):
    box = await sku(client, category_id="sealed", name="Booster Box", shelf_price_cents=220000, quantity=2, cost_cents=150000)
    coke = await sku(client, category_id="drink", name="Coca-Cola", shelf_price_cents=2500, quantity=10)
    sleeving = await sku(client, category_id="service", name="Enfundado", shelf_price_cents=1000)
    return box, coke, sleeving


def pay(amount, method="cash", **kw):
    return {"method": method, "amount_cents": amount, **kw}


async def test_mixed_ticket_split_payment(stock, client):
    box, coke, sleeving = stock
    r = await client.post("/api/v1/sales", json={
        "lines": [{"sku_id": box["id"]}, {"sku_id": coke["id"], "quantity": 2},
                  {"sku_id": sleeving["id"]}, {"description": "Dados sueltos", "category_id": "accessory", "unit_shelf_cents": 3000}],
        "ticket_discount_cents": 1000, "expected_total_cents": 228000,
        "payments": [pay(100000, tendered_cents=100500), pay(128000, "card", reference="1234")]})
    assert r.status_code == 201, r.text
    s = r.json()
    assert (s["number"][5:], s["total_cents"], s["discount_cents"], s["change_cents"]) == ("000001", 228000, 1000, 500)
    assert s["net_cents"] + s["tax_cents"] == s["total_cents"]
    assert sum(l["ticket_discount_cents"] for l in s["lines"]) == 1000
    assert [p["method"] for p in s["payments"]] == ["cash", "card"]
    stocks = {i["name"]: i["quantity"] for i in (await client.get("/api/v1/skus", params={"active": True})).json()["items"]}
    assert stocks == {"Booster Box": 1, "Coca-Cola": 8, "Enfundado": 0}


async def test_server_rejects_mismatched_total(stock, client):
    box = stock[0]
    r = await client.post("/api/v1/sales", json={"lines": [{"sku_id": box["id"]}], "expected_total_cents": 219999,
                                                 "payments": [pay(219999)]})
    assert r.status_code == 409 and r.json()["detail"]["actual"] == 220000


async def test_payments_must_equal_total_and_oversell_rejected(stock, client):
    box, coke, _ = stock
    assert (await client.post("/api/v1/sales", json={"lines": [{"sku_id": coke["id"]}],
                                                     "payments": [pay(2000)]})).status_code == 422
    assert (await client.post("/api/v1/sales", json={"lines": [{"sku_id": coke["id"]}],
                                                     "payments": [pay(2500, "bitcoin")]})).status_code == 422
    r = await client.post("/api/v1/sales", json={"lines": [{"sku_id": box["id"], "quantity": 3}],
                                                 "payments": [pay(660000)]})
    assert r.status_code == 409
    assert (await client.get(f"/api/v1/skus/{box['id']}")).json()["quantity"] == 2  # nothing taken


async def test_percent_discounts_and_price_override(stock, client):
    coke = stock[1]
    r = (await client.post("/api/v1/sales", json={
        "lines": [{"sku_id": coke["id"], "quantity": 4, "line_discount_bp": 1000, "unit_shelf_cents": 2000}],
        "ticket_discount_bp": 500, "payments": [pay(6840)]})).json()
    assert r["lines"][0]["line_discount_cents"] == 800 and r["discount_cents"] == 800 + 360 and r["total_cents"] == 6840


async def test_void_restores_stock_once(stock, client):
    box = stock[0]
    s = (await client.post("/api/v1/sales", json={"lines": [{"sku_id": box["id"]}], "payments": [pay(220000)]})).json()
    v = await client.post(f"/api/v1/sales/{s['id']}/void", json={"reason": "wrong item"})
    assert v.json()["status"] == "voided"
    assert (await client.get(f"/api/v1/skus/{box['id']}")).json()["quantity"] == 2
    assert (await client.post(f"/api/v1/sales/{s['id']}/void")).status_code == 409
    report = (await client.get("/api/v1/sales/reports/daily")).json()
    assert (report["sales_count"], report["voided_count"]) == (0, 1)


async def test_receipt_and_history(stock, client):
    await client.patch("/api/v1/admin/settings/receipt_store_name", json={"value": "Tienda Rift"})
    coke = stock[1]
    s = (await client.post("/api/v1/sales", json={"lines": [{"sku_id": coke["id"]}], "payments": [pay(2500)]})).json()
    rec = (await client.get(f"/api/v1/sales/{s['id']}/receipt")).json()
    assert rec["store"]["store_name"] == "Tienda Rift"
    assert rec["sale"]["tax_by_rate"] == [{"rate_bp": 1600, "net_cents": 2155, "tax_cents": 345, "total_cents": 2500}]
    assert (await client.get("/api/v1/sales")).json()["total"] == 1


async def test_custom_line_validation_and_unpriced_sku(client):
    nopr = await sku(client, category_id="accessory", name="Unpriced", quantity=1)
    assert (await client.post("/api/v1/sales", json={"lines": [{"sku_id": nopr["id"]}],
                                                     "payments": [pay(100)]})).status_code == 422
    assert (await client.post("/api/v1/sales", json={"lines": [{"description": "x", "unit_shelf_cents": 100}],
                                                     "payments": [pay(100)]})).status_code == 422


async def test_singles_page_routes_on_skus(riftbound, snapshot, tmp_path, client):  # noqa: F811
    await run_sync(snapshot, tmp_path)
    body = {"card_id": "riftbound:ogn:001/298", "quantity": 2, "finish": "foil", "shelf_price_cents": 4550, "unit_cost_cents": 2000}
    item = (await client.post("/api/v1/skus/receive-single", json=body)).json()
    assert item["finish"] == "foil" and item["shelf_price_cents"] == 4550 and item["quantity"] == 2
    again = (await client.post("/api/v1/skus/receive-single", json={"card_id": body["card_id"], "finish": "foil"})).json()
    assert again["id"] == item["id"] and again["quantity"] == 3
    fresh = (await client.post("/api/v1/skus/receive-single", json={"card_id": body["card_id"], "condition": "LP"})).json()
    assert fresh["id"] != item["id"] and fresh["shelf_price_cents"]  # new SKU gets the suggested price
    page = (await client.get("/api/v1/skus", params={"category": "single", "q": "Blazing", "market": True, "sort": "price_desc"})).json()
    assert page["total"] == 2 and page["items"][0]["set_id"] and page["items"][0]["market_mxn_cents"]
    assert (await client.get("/api/v1/skus", params={"category": "single", "condition": "LP"})).json()["total"] == 1
    r = (await client.post("/api/v1/skus/reprice", json={"sku_ids": [item["id"]]})).json()
    assert r == {"updated": 1, "checked": 1}
    csv = await client.get("/api/v1/skus/export.csv", params={"category": "single"})
    assert csv.status_code == 200 and "Blazing Scorcher" in csv.text


async def test_card_search_and_lookup_show_shelf_prices(riftbound, snapshot, tmp_path, client):  # noqa: F811
    await run_sync(snapshot, tmp_path)
    await client.post("/api/v1/skus/receive-single", json={"card_id": "riftbound:ogn:001/298", "quantity": 2, "shelf_price_cents": 3000})
    hits = (await client.get("/api/v1/public/catalog/search", params={"q": "Blazing Scorcher"})).json()
    hit = next(h for h in hits if h["id"] == "riftbound:ogn:001/298")
    assert hit["in_store"][0]["shelf_price_cents"] == 3000 and hit["in_store"][0]["sellable"] == 2
    look = (await client.get("/api/v1/public/catalog/prices/lookup", params={"card_id": "riftbound:ogn:001/298"})).json()
    assert look["in_store"][0]["condition"] == "NM"


async def test_barcode_lookup_for_pos(client):
    s = await sku(client, category_id="snack", name="Takis", shelf_price_cents=1800, barcodes=["757528"])
    assert (await client.get("/api/v1/skus/lookup", params={"code": "757528"})).json()["id"] == s["id"]
    assert (await client.get("/api/v1/skus/lookup", params={"code": "nope"})).status_code == 404


async def test_shop_lists_online_skus(client, db):
    s = await sku(client, category_id="sealed", name="Bundle", shelf_price_cents=99900, quantity=3)
    await client.patch(f"/api/v1/skus/{s['id']}", json={"available_online": True, "online_quantity": 2})
    items = (await client.get("/api/v1/public/shop/products")).json()["items"]
    assert [(i["id"], i["price"], i["available"]) for i in items] == [(s["id"], 999.0, 2)]


def test_switch_over_deletes_poc_data_and_keeps_catalog(tmp_path):
    db = tmp_path / "poc.db"
    cfg = alembic_config(db)
    command.upgrade(cfg, "8e5f3b2c1d66")
    eng = create_engine(f"sqlite:///{db}")
    with eng.begin() as c:
        c.execute(text("INSERT INTO game (id, name, enabled, created_at) VALUES ('mtg', 'Magic', 1, CURRENT_TIMESTAMP)"))
        c.execute(text("INSERT INTO card_set (id, game_id, code, name) VALUES ('mtg:x', 'mtg', 'x', 'X')"))
        c.execute(text("INSERT INTO card (id, game_id, set_id, collector_number, name_en, created_at, updated_at) VALUES ('mtg:x:1', 'mtg', 'mtg:x', '1', 'A', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"))
        c.execute(text("INSERT INTO inventory_item (card_id, quantity, condition, language, is_foil, available_online, online_quantity, added_at, updated_at) VALUES ('mtg:x:1', 3, 'NM', 'en', 0, 0, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"))
        c.execute(text("INSERT INTO customer (email, hashed_password, name, is_active, created_at) VALUES ('a@b', 'x', 'Juan', 1, CURRENT_TIMESTAMP)"))
        c.execute(text("INSERT INTO tournament (name, game_id) VALUES ('test', 'mtg')"))
        c.execute(text("INSERT INTO sale (subtotal, discount, tax, total, payment_method, created_at) VALUES (1, 0, 0, 1, 'cash', CURRENT_TIMESTAMP)"))
    eng.dispose()

    command.upgrade(cfg, "head")

    eng = create_engine(f"sqlite:///{db}")
    names = set(inspect(eng).get_table_names())
    assert not {"inventory_item", "product", "sale_item", "order_item"} & names
    with eng.connect() as c:
        for t in ("customer", "tournament", "sale", '"order"', "trade_in"):
            assert c.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar() == 0, t
        assert c.execute(text("SELECT COUNT(*) FROM card")).scalar() == 1
        cols = {col["name"] for col in inspect(eng).get_columns("sale")}
    eng.dispose()
    assert {"number", "total_cents", "tax_cents", "status"} <= cols


async def test_shop_home_and_filters(client, db):
    from app.models.game import Game
    if await db.get(Game, "riftbound") is None:
        db.add(Game(id="riftbound", name="Riftbound", enabled=True))
        await db.commit()
    box = await sku(client, category_id="sealed", game_id="riftbound", name="Origins Booster Box", shelf_price_cents=180000, quantity=2)
    mat = await sku(client, category_id="accessory", name="Playmat S7", shelf_price_cents=45000, quantity=5)
    coke = await sku(client, category_id="drink", name="Coca-Cola", shelf_price_cents=2500, quantity=10)
    for s in (box, mat, coke):
        await client.patch(f"/api/v1/skus/{s['id']}", json={"available_online": True, "online_quantity": 1})
    await client.patch("/api/v1/admin/settings/store_whatsapp", json={"value": "5215512345678"})
    home = (await client.get("/api/v1/public/shop/home")).json()
    assert home["store"]["whatsapp"] == "5215512345678" and home["store"]["display_name"] == "Sector Seven"
    assert {c["id"]: c["count"] for c in home["categories"]} == {"single": 0, "sealed": 1, "board_game": 0, "accessory": 1, "hobby": 0, "printed_3d": 0}
    rift = next(g for g in home["games"] if g["id"] == "riftbound")
    assert rift["products"] == 1 and home["games"][0]["id"] == "riftbound"
    assert {a["name"] for a in home["new_arrivals"]} == {"Origins Booster Box", "Playmat S7"}  # drinks never online
    acc = (await client.get("/api/v1/public/shop/products", params={"category": "accessory"})).json()["items"]
    assert [i["name"] for i in acc] == ["Playmat S7"]
    folder = (await client.get("/api/v1/public/shop/products", params={"category": "accessory,hobby,printed_3d"})).json()["items"]
    assert [i["name"] for i in folder] == ["Playmat S7"]                    # header folder: several categories at once
    cheap_first = (await client.get("/api/v1/public/shop/products", params={"sort": "price_asc"})).json()["items"]
    assert [i["name"] for i in cheap_first] == ["Playmat S7", "Origins Booster Box"]


async def test_shop_card_detail_groups_by_condition(riftbound, snapshot, tmp_path, client):  # noqa: F811
    await run_sync(snapshot, tmp_path)
    cid = "riftbound:ogn:001/298"
    ids = []
    for cond, lang, fin, price in (("NM", "en", "normal", 5000), ("NM", "es", "normal", 4500),
                                   ("LP", "en", "foil", 9000), ("HP", "en", "normal", 1500)):
        s = await sku(client, source="card", card_id=cid, condition=cond, language=lang, finish=fin,
                      shelf_price_cents=price, quantity=2)
        ids.append(s["id"])
    for i in ids[:3]:  # the HP copy isn't online
        await client.patch(f"/api/v1/skus/{i}", json={"available_online": True, "online_quantity": 2})
    d = (await client.get("/api/v1/public/shop/card", params={"id": cid})).json()
    by = {c["condition"]: c["offers"] for c in d["conditions"]}
    assert set(d["finishes"]) >= {"normal", "foil"} and d["market"]
    assert by["LP"]["foil"]["price_cents"] == 9000 and by["HP"] == {} and by["MP"] == {}
    assert by["NM"]["normal"]["price_cents"] == 4500 and by["NM"]["normal"]["languages"] == ["en", "es"]
    assert d["in_stock"] == 6 and d["card"]["name"] == "Blazing Scorcher"
    assert (await client.get("/api/v1/public/shop/card", params={"id": "nope"})).status_code == 404
    # E11 R1/R4: chosen finish, finish options, other printings of the same card
    assert d["finish"] == "normal"                                            # cheapest in stock
    opts = {o["finish"]: o for o in d["finish_options"]}
    assert opts["normal"]["price"] == 45.0 and opts["foil"]["available"] == 2 and not opts["foil"]["sold_out"]
    assert (await client.get("/api/v1/public/shop/card", params={"id": cid, "finish": "foil"})).json()["finish"] == "foil"
    assert (await client.get("/api/v1/public/shop/card", params={"id": cid, "finish": "zzz"})).json()["finish"] == "normal"
    from app.database import async_session
    from app.models.card import Card
    async with async_session() as db:
        me = await db.get(Card, cid)
        db.add_all([Card(id="riftbound:ogn:e11a", game_id="riftbound", set_id=me.set_id, collector_number="e11a",
                         name_en="Blazing Scorcher (Alternate Art)", treatment="Alternate Art", print_group=me.print_group),
                    Card(id="riftbound:ogn:e11b", game_id="riftbound", set_id=me.set_id, collector_number="e11b",
                         name_en="Blazing Scorcher (Overnumbered)", treatment="Overnumbered", treatment_tags='["overnumbered"]',
                         print_group=me.print_group)])
        await db.commit()
    alt = await sku(client, source="card", card_id="riftbound:ogn:e11b", condition="NM", language="en", finish="normal",
                    shelf_price_cents=99000, quantity=1)
    await client.patch(f"/api/v1/skus/{alt['id']}", json={"available_online": True, "online_quantity": 1})
    d = (await client.get("/api/v1/public/shop/card", params={"id": cid})).json()
    others = d["other_printings"]
    assert (others[0]["card_id"], others[0]["available"]) == ("riftbound:ogn:e11b", 1)
    assert others[-1]["card_id"] == "riftbound:ogn:e11a" and others[-1]["price"] is None     # no price: last
    assert any(o["card_id"].startswith("riftbound:opp:") and o["price_kind"] == "market" for o in others)  # real reprint
    assert others[0]["price"] == 990.0 and others[0]["price_kind"] == "ours" and others[0]["base_name"] == "Blazing Scorcher"
    assert others[0]["treatment"] == "Overnumbered" and d["other_counts"]["available"] == 1 and d["other_counts"]["total"] == len(others) >= 3
    assert d["card"]["base_name"] == "Blazing Scorcher" and "icon_url" in d["card"]["set"]
    # E11 R1.3: the shop list has one tile per variant (card + finish), cheapest copy, all conditions
    lst = (await client.get("/api/v1/public/shop/cards", params={"q": "Blazing Scorcher", "sort": "price_asc"})).json()
    tiles = [(i["card_id"], i["finish"], i["price_cents"], i["available"], i["conditions"]) for i in lst["items"]]
    assert tiles == [(cid, "normal", 4500, 4, ["NM"]), (cid, "foil", 9000, 2, ["LP"]), ("riftbound:ogn:e11b", "normal", 99000, 1, ["NM"])]
    assert lst["total"] == 3 and lst["items"][1]["is_foil"] and lst["items"][0]["several_prices"]
    assert lst["items"][2]["treatment"] == "Overnumbered" and lst["items"][2]["base_name"] == "Blazing Scorcher"
    assert {"tag": "overnumbered", "count": 1} in lst["treatments"]
    home = (await client.get("/api/v1/public/shop/home")).json()["new_arrivals"]
    keys = [(a.get("card_id"), a.get("finish")) for a in home if a["kind"] == "card"]
    assert len(keys) == len(set(keys)) and (cid, "normal") in keys          # one tile per card + finish
    norm = next(a for a in home if a.get("card_id") == cid and a["finish"] == "normal")
    assert [b["condition"] for b in norm["by_condition"]] == ["NM"] and norm["available"] == 4
    assert [(b["condition"], b["price_cents"], b["available"]) for b in lst["items"][0]["by_condition"]] == [("NM", 4500, 4)]
    only = (await client.get("/api/v1/public/shop/cards", params={"q": "Blazing", "treatment": "overnumbered"})).json()
    assert [i["card_id"] for i in only["items"]] == ["riftbound:ogn:e11b"] and only["total"] == 1


async def test_public_product_page_and_legal_texts(client, anon):
    r = await client.post("/api/v1/skus", json={"category_id": "hobby", "name": "Set de pinturas", "shelf_price_cents": 45000,
                                                "quantity": 3, "available_online": True, "online_quantity": 3})
    sku = r.json()
    await client.patch(f"/api/v1/skus/{sku['id']}", json={"online_quantity": 3})
    d = (await anon.get(f"/api/v1/public/shop/products/{sku['id']}")).json()
    assert d["name"] == "Set de pinturas" and d["product_type"] == "hobby" and d["available"] == 3
    hidden = (await client.post("/api/v1/skus", json={"category_id": "drink", "name": "Coca", "shelf_price_cents": 2500})).json()
    assert (await anon.get(f"/api/v1/public/shop/products/{hidden['id']}")).status_code == 404   # POS-only category
    legal = (await anon.get("/api/v1/public/shop/legal")).json()
    assert legal["pickup"] and legal["privacy"] and legal["terms"]
