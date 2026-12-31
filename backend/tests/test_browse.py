"""E13 task 2: browse singles by game and set."""
from app.catalog import slugs
from app.models.card import Card
from app.models.game import CardSet, Game


async def _setup(db, client):
    g = await db.get(Game, "riftbound")
    if g is None:
        db.add(Game(id="riftbound", name="Riftbound", catalog_source="tcgcsv", price_source="tcgcsv", enabled=True))
    else:
        g.enabled = True
    db.add(CardSet(id="riftbound:br1", game_id="riftbound", code="BR1", name="Browse One", released_at="2026-06-01"))
    rows = [("001/010", "Ahri", '["Calm"]', "Champion Unit", 3, "Rare"), ("002/010", "Brand", '["Fury"]', "Unit", 5, "Common"),
            ("003/010", "Caitlyn", '["Fury", "Order"]', "Spell", 2, "Epic"), ("010/010", "Zed", '["Chaos"]', "Unit", 7, "Rare")]
    for num, name, colors, t, cost, rar in rows:
        db.add(Card(id=f"riftbound:br1:{num}", game_id="riftbound", set_id="riftbound:br1", collector_number=num, name_en=name,
                    colors=colors, card_type=t, cost=cost, rarity=rar))
    await db.commit()
    await slugs.fill_all(db)
    await db.commit()
    for cid, fin, cents in (("riftbound:br1:002/010", "normal", 3000), ("riftbound:br1:002/010", "foil", 9000), ("riftbound:br1:010/010", "normal", 50000)):
        r = await client.post("/api/v1/skus", json={"source": "card", "card_id": cid, "condition": "NM", "language": "en", "finish": fin,
                                                    "shelf_price_cents": cents, "quantity": 1})
        await client.patch(f"/api/v1/skus/{r.json()['id']}", json={"available_online": True, "online_quantity": 1})


async def test_games_sets_and_set_pages(db, client, anon):
    await _setup(db, client)
    games = (await anon.get("/api/v1/public/shop/browse/games")).json()
    assert any(g["game_id"] == "riftbound" and g["variants"] >= 3 for g in games)
    s = (await anon.get("/api/v1/public/shop/browse/sets", params={"game": "riftbound"})).json()
    br = next(x for x in s["sets"] if x["slug"] == "riftbound/br1")
    assert br["variants"] == 3 and s["attributes"]["color"]["es"] == "Dominio"
    url = "/api/v1/public/shop/browse/cards"
    stock = (await anon.get(url, params={"game": "riftbound", "set": "br1", "in_stock": 1})).json()
    assert [(i["card_id"], i["finish"]) for i in stock["items"]] == [("riftbound:br1:002/010", "normal"), ("riftbound:br1:002/010", "foil"),
                                                                     ("riftbound:br1:010/010", "normal")]
    whole = (await anon.get(url, params={"game": "riftbound", "set": "br1"})).json()
    assert whole["total"] == 4 and [i["card_id"][-6:] for i in whole["items"]] == ["01/010", "02/010", "02/010", "03/010", "10/010"]
    ahri = whole["items"][0]
    assert ahri["available"] == 0 and ahri["price"] is None and ahri["sold_out"]
    f = whole["facets"]
    assert {"value": "Fury", "count": 2} in f["color"] and {"value": "Unit", "count": 2} in f["type"] and f["finish"]
    for params, want in (({"color": "Fury"}, ["02/010", "02/010", "03/010"]), ({"color": "Fury,Order", "color_mode": "exact"}, ["03/010"]),
                         ({"cost": "5-"}, ["02/010", "02/010", "10/010"]), ({"cost": "2"}, ["03/010"]), ({"type": "unit"}, ["01/010", "02/010", "02/010", "10/010"]),
                         ({"rarity": "rare"}, ["01/010", "10/010"]), ({"q": "t:spell"}, ["03/010"]), ({"finish": "foil"}, ["02/010"]),
                         ({"price": "-100"}, ["02/010", "02/010"]), ({"in_stock": 1, "sort": "price_desc"}, ["10/010", "02/010", "02/010"])):
        got = (await anon.get(url, params={"game": "riftbound", "set": "br1", **params})).json()
        assert [i["card_id"][-6:] for i in got["items"]] == want, (params, got["items"])
    assert (await anon.get(url, params={"game": "riftbound", "set": "br1", "q": "zz:1"})).json()["unknown"] == ["zz:1"]
    nf = await anon.get(url, params={"game": "riftbound", "set": "br2"})
    assert nf.status_code == 404 and nf.json()["detail"]["suggestions"][0]["slug"] == "riftbound/br1"
    assert (await anon.get(url, params={"game": "nope", "set": "x"})).status_code == 404
    card = (await anon.get("/api/v1/public/shop/card", params={"slug": "riftbound/br1/002-010-brand"})).json()
    assert card["card"]["set"]["slug"] == "riftbound/br1"


async def test_sealed_tree(db, client, anon):
    from app.models.catalog import CatalogProduct
    await _setup(db, client)
    db.add_all([CatalogProduct(id="tcg:77001", tcgplayer_id=77001, game_id="riftbound", set_id="riftbound:br1", name="BR1 Booster Box", product_type="booster_box"),
                CatalogProduct(id="tcg:77002", tcgplayer_id=77002, game_id="riftbound", set_id="riftbound:br1", name="BR1 Bundle", product_type="bundle")])
    await db.commit()
    for pid, cents in (("tcg:77001", 200000), ("tcg:77002", 90000)):
        r = await client.post("/api/v1/skus", json={"source": "catalog_product", "catalog_product_id": pid, "shelf_price_cents": cents, "quantity": 1})
        await client.patch(f"/api/v1/skus/{r.json()['id']}", json={"available_online": True, "online_quantity": 1})
    assert any(g["game_id"] == "riftbound" for g in (await anon.get("/api/v1/public/shop/browse/sealed/games")).json())
    s = (await anon.get("/api/v1/public/shop/browse/sealed/sets", params={"game": "riftbound"})).json()
    assert s["sets"][0]["slug"] == "riftbound/br1" and s["sets"][0]["products"] == 2
    url = "/api/v1/public/shop/browse/sealed/products"
    d = (await anon.get(url, params={"game": "riftbound", "set": "br1", "sort": "price_asc"})).json()
    assert [i["name"] for i in d["items"]] == ["BR1 Bundle", "BR1 Booster Box"] and d["items"][0]["slug"].startswith("riftbound/br1/")
    assert [i["name"] for i in (await anon.get(url, params={"game": "riftbound", "type": "booster_box"})).json()["items"]] == ["BR1 Booster Box"]
    assert {f["value"] for f in d["facets"]["type"]} == {"booster_box", "bundle"}
    seo = (await anon.get("/api/v1/public/seo/head/sellado/riftbound/br1")).text
    assert "Browse One" in seo and "Sellado" in seo
    seo = (await anon.get("/api/v1/public/seo/head/carta/riftbound/br1")).text
    assert "<title>Browse One · Riftbound" in seo and "/carta/riftbound/br1" in seo
    assert "<title>Riftbound · Singles" in (await anon.get("/api/v1/public/seo/head/carta/riftbound")).text
    sm = (await anon.get("/api/v1/public/seo/sitemap.xml")).text
    assert "/carta/riftbound/br1?in_stock=1" in sm.replace("&amp;", "&") and "/sellado/riftbound/br1" in sm
