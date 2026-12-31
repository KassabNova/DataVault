"""E11 task 5: head tags, schema.org Product blocks and the sitemap."""
import json
import re

from app.models.card import Card
from app.models.game import CardSet, Game


def _ld(html: str) -> dict:
    return json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1))


async def test_card_product_default_heads_and_sitemap(client, anon, db):
    g = await db.get(Game, "riftbound")
    if g is None:
        db.add(Game(id="riftbound", name="Riftbound", catalog_source="tcgcsv", price_source="tcgcsv", enabled=True))
    else:
        g.enabled = True
    db.add(CardSet(id="riftbound:seo", game_id="riftbound", code="seo", name="Search Set"))
    db.add(Card(id="riftbound:seo:7", game_id="riftbound", set_id="riftbound:seo", collector_number="7",
                name_en="Ahri </script><b> (Alternate Art)", treatment="Alternate Art", image_url_large="https://img/x.jpg",
                metadata_=json.dumps({"rules_text": "Draw a card."})))
    await db.commit()
    r = await client.post("/api/v1/skus", json={"source": "card", "card_id": "riftbound:seo:7", "condition": "NM", "language": "en",
                                                "finish": "foil", "shelf_price_cents": 123450, "quantity": 1})
    await client.patch(f"/api/v1/skus/{r.json()['id']}", json={"available_online": True, "online_quantity": 1})

    h = (await anon.get("/api/v1/public/seo/head/carta", params={"id": "riftbound:seo:7"})).text
    assert "<title>Ahri &lt;/script&gt;&lt;b&gt; (SEO 7) / Alternate Art / Foil · Sector Seven</title>" in h
    assert "</script><b>" not in h.split('application/ld+json">')[1].split("</script>")[0]   # can't break out of the block
    ld = _ld(h)
    assert ld["@type"] == "Product" and ld["offers"]["price"] == "1234.50" and ld["offers"]["priceCurrency"] == "MXN"
    assert ld["offers"]["availability"].endswith("InStock") and ld["image"] == ["https://img/x.jpg"] and ld["description"] == "Draw a card."
    assert 'property="og:type" content="product"' in h and "finish=foil" in h
    sold = (await anon.get("/api/v1/public/seo/head/carta", params={"id": "riftbound:seo:7", "finish": "normal"})).text
    assert "offers" not in _ld(sold) and "pregunta por ella" in sold          # no price for that finish: no offer

    p = (await client.post("/api/v1/skus", json={"category_id": "hobby", "name": "Pinceles", "shelf_price_cents": 15000,
                                                 "quantity": 2, "available_online": True, "online_quantity": 2})).json()
    await client.patch(f"/api/v1/skus/{p['id']}", json={"online_quantity": 2})
    ph = (await anon.get(f"/api/v1/public/seo/head/producto/{p['id']}")).text
    assert _ld(ph)["offers"]["itemCondition"].endswith("NewCondition") and "<title>Pinceles · Sector Seven</title>" in ph

    home = (await anon.get("/api/v1/public/seo/head/")).text
    assert _ld(home)["@type"] == "Store" and "<title>" in home
    assert "<title>Eventos y torneos" in (await anon.get("/api/v1/public/seo/head/eventos")).text
    assert 'name="robots" content="noindex"' in (await anon.get("/api/v1/public/seo/head/tienda/caja")).text
    assert "<title>" in (await anon.get("/api/v1/public/seo/head/carta", params={"id": "nope"})).text   # never fails

    sm = await anon.get("/api/v1/public/seo/sitemap.xml")
    assert sm.headers["content-type"].startswith("application/xml")
    assert "/carta?id=riftbound%3Aseo%3A7&amp;finish=foil" in sm.text and "/producto/hobby/pinceles<" in sm.text   # no slug yet: old form
