"""E15: the condition guide (texts, buylist %, owner photos) and «Firmada» / «Alterada» marks on singles."""
import io

from app.models.card import Card
from app.models.game import CardSet, Game

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


async def test_guide_texts_percentages_and_photos(client, anon, tmp_path, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    g = (await anon.get("/api/v1/public/shop/conditions")).json()
    codes = [c["code"] for c in g["conditions"]]
    assert codes == ["NM", "LP", "MP", "HP", "DMG"] and g["conditions"][0]["photo"] is None
    assert [c["buy_pct"] for c in g["conditions"]] == [100, 85, 70, 50, 25] and g["credit_bonus_pct"] == 115
    assert len(g["table"]) >= 5 and all(len(r["marks"]) == 5 for r in g["table"]) and any("Firmadas" in s for s in g["special"])
    assert "market" not in str(g)
    # the owner edits a text and the guide follows
    assert (await client.patch("/api/v1/admin/settings/condition_lp_text", json={"value": "Nuestro LP."})).status_code == 200
    assert (await anon.get("/api/v1/public/shop/conditions")).json()["conditions"][1]["text"] == "Nuestro LP."
    # photos: owner only, validated, public URL, removable
    assert (await anon.post("/api/v1/admin/conditions/nm/photo", files={"image": ("a.png", io.BytesIO(PNG), "image/png")})).status_code == 401
    assert (await client.post("/api/v1/admin/conditions/nm/photo", files={"image": ("a.png", io.BytesIO(b"<html>"), "image/png")})).status_code == 415
    assert (await client.post("/api/v1/admin/conditions/zz/photo", files={"image": ("a.png", io.BytesIO(PNG), "image/png")})).status_code == 404
    r = (await client.post("/api/v1/admin/conditions/nm/photo", files={"image": ("a.png", io.BytesIO(PNG), "image/png")})).json()
    assert r["photo"].startswith("/api/v1/public/shop/images/")
    assert (await anon.get(r["photo"])).status_code == 200
    assert (await anon.get("/api/v1/public/shop/conditions")).json()["conditions"][0]["photo"] == r["photo"]
    assert (await client.delete("/api/v1/admin/conditions/nm/photo")).status_code == 204
    assert (await anon.get("/api/v1/public/shop/conditions")).json()["conditions"][0]["photo"] is None


async def _card(db):
    g = await db.get(Game, "mtg")
    if g is None:
        db.add(Game(id="mtg", name="Magic", catalog_source="scryfall", price_source="scryfall", enabled=True))
    else:
        g.enabled = True
    db.add(CardSet(id="mtg:mk1", game_id="mtg", code="mk1", name="Marcas"))
    db.add(Card(id="mtg:mk1:1", game_id="mtg", set_id="mtg:mk1", collector_number="1", name_en="Firmable", slug="mtg/mk1/1-firmable"))
    await db.commit()


async def test_signed_copy_is_its_own_sku_and_shows_on_the_card_page(client, anon, db):
    await _card(db)
    body = {"source": "card", "card_id": "mtg:mk1:1", "condition": "LP", "language": "en", "finish": "normal", "quantity": 1}
    plain = await client.post("/api/v1/skus", json={**body, "shelf_price_cents": 10000})
    signed = await client.post("/api/v1/skus", json={**body, "marks": ["signed"], "shelf_price_cents": 30000})
    assert plain.status_code == signed.status_code == 201, signed.text
    s = signed.json()
    assert s["marks"] == ["signed"] and s["name"].endswith("· Firmada") and s["id"] != plain.json()["id"]
    assert (await client.post("/api/v1/skus", json={**body, "marks": ["signed"]})).status_code in (409, 400)   # duplicate
    assert (await client.post("/api/v1/skus", json={**body, "marks": ["graded"]})).status_code in (400, 422)
    for sid in (plain.json()["id"], s["id"]):
        await client.patch(f"/api/v1/skus/{sid}", json={"available_online": True, "online_quantity": 1})
    card = (await anon.get("/api/v1/public/shop/card", params={"slug": "mtg/mk1/1-firmable"})).json()
    lp = next(c for c in card["conditions"] if c["condition"] == "LP")
    assert lp["offers"]["normal"]["price_cents"] == 10000                     # the plain copy, not the signed one
    assert lp["marked"]["normal"][0]["marks"] == ["Firmada"] and lp["marked"]["normal"][0]["price_cents"] == 30000
    # the mark can change in Inventario, but not onto another SKU's combination
    r = await client.patch(f"/api/v1/skus/{s['id']}", json={"marks": ["altered", "signed"]})
    assert r.status_code == 200 and r.json()["marks"] == ["altered", "signed"] and r.json()["name"].endswith("· Alterada · Firmada")
    assert (await client.patch(f"/api/v1/skus/{s['id']}", json={"marks": []})).status_code in (400, 409, 422)


async def test_single_names_carry_the_printing(client, db):
    from app.services.skus import rename_singles
    from app.models.sku import Sku
    await _card(db)
    db.add(Card(id="mtg:mk1:369", game_id="mtg", set_id="mtg:mk1", collector_number="369", name_en="Firmable",
                treatment="Showcase · Phyrexian"))
    await db.commit()
    a = (await client.post("/api/v1/skus", json={"source": "card", "card_id": "mtg:mk1:369", "condition": "NM", "language": "en", "finish": "foil"})).json()
    assert a["name"] == "Firmable · MK1 369 · Showcase · Phyrexian · NM · EN · Foil"
    s = await db.get(Sku, a["id"])
    s.name = "Firmable · NM · EN · Foil"                               # an old-style name
    await db.commit()
    assert await rename_singles(db) == 1 and await rename_singles(db) == 0
    await db.commit()
    db.expire_all()
    assert (await db.get(Sku, a["id"])).name == "Firmable · MK1 369 · Showcase · Phyrexian · NM · EN · Foil"
