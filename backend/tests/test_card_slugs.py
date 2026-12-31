"""Readable card URLs."""
from app.catalog import slugs
from app.models.card import Card
from app.models.game import CardSet, Game


def test_parts_and_paths():
    assert slugs.part("131/219") == "131-219" and slugs.part("101★") == "101-star" and slugs.part("AAZ030 // AAZ031") == "aaz030-aaz031"
    assert slugs.part("!/28") == "exclamation-28" and slugs.part("Sheoldred, the Apocalypse") == "sheoldred-the-apocalypse"
    assert slugs.base("mtg:dmu:369", "mtg", "mtg:dmu", "369", "Sheoldred, the Apocalypse") == "mtg/dmu/369-sheoldred-the-apocalypse"
    assert slugs.base("x", "riftbound", "riftbound:ogn", "001/298", "Kai'Sa (Alternate Art)") == "riftbound/ogn/001-298-kai-sa"
    assert slugs.card_path("mtg/dmu/369-x", "mtg:dmu:369", "foil") == "/carta/mtg/dmu/369-x/foil"
    assert slugs.card_path("mtg/dmu/369-x", "mtg:dmu:369", "normal") == "/carta/mtg/dmu/369-x/normal"
    assert slugs.card_path("mtg/dmu/369-x", "mtg:dmu:369") == "/carta/mtg/dmu/369-x"
    assert slugs.card_path("a/b/1-c", "a:b:1", "first_foil") == "/carta/a/b/1-c/first-foil"
    assert slugs.card_path(None, "mtg:dmu:369", "foil") == "/carta?id=mtg%3Admu%3A369&finish=foil"
    assert slugs.split_path("mtg/dmu/369-x/first-foil") == ("mtg/dmu/369-x", "first_foil")
    assert slugs.split_path("mtg/dmu/369-x") == ("mtg/dmu/369-x", None)


async def test_fill_unique_and_lookup(db, anon):
    g = await db.get(Game, "mtg")
    if g is None:
        db.add(Game(id="mtg", name="Magic", catalog_source="scryfall", price_source="scryfall", enabled=True))
    else:
        g.enabled = True
    db.add(CardSet(id="mtg:sl1", game_id="mtg", code="sl1", name="Slugs"))
    db.add_all([Card(id="mtg:sl1:101", game_id="mtg", set_id="mtg:sl1", collector_number="101", name_en="Bolt"),
                Card(id="mtg:sl1:101 ", game_id="mtg", set_id="mtg:sl1", collector_number="101 ", name_en="Bolt")])   # same slug base
    await db.commit()
    assert await slugs.fill(db) >= 2
    await db.commit()
    a, b = await db.get(Card, "mtg:sl1:101"), await db.get(Card, "mtg:sl1:101 ")
    assert a.slug == "mtg/sl1/101-bolt" and b.slug == "mtg/sl1/101-bolt-2"
    assert await slugs.fill(db) == 0
    r = (await anon.get("/api/v1/public/shop/card", params={"slug": "mtg/sl1/101-bolt", "finish": "foil"})).json()
    assert r["card"]["id"] == "mtg:sl1:101" and r["card"]["slug"] == "mtg/sl1/101-bolt"
    assert (await anon.get("/api/v1/public/shop/card", params={"slug": "nope/x/1"})).status_code == 404
    head = (await anon.get("/api/v1/public/seo/head/carta/mtg/sl1/101-bolt/foil")).text
    assert '<link rel="canonical" href="' in head and "/carta/mtg/sl1/101-bolt/foil" in head
