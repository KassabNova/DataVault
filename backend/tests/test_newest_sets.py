"""E16: newest main sets per game for the TCG menu."""
from datetime import date

from app.catalog import newest_sets
from app.catalog.newest_sets import main_set
from app.models.card import Card
from app.models.catalog import CatalogProduct
from app.models.game import CardSet, Game

# live set names on 2027-01-01 (main = True)
NAMES = {
    "Star Trek": True, "Reality Fracture": True, "Radiance": True, "Vendetta": True, "ME06: Delta Reign": True,
    "OP18: The Dominance of God": True, "EB05: Extra Booster One Piece Heroines Edition Vol. 2": True, "Hyperia City": True,
    "Star Trek Commander": False, "Star Trek Tokens": False, "Reality Fracture Promos": False, "Gift of the Rift Bundle": False,
    "Riftbound Bundles": False, "EX Trainer Kit 1: Latias & Latios": False, "Miscellaneous Cards & Products": False,
    "ME: 30th Celebration": False, "ST-37: Starter Deck 37 The Desert Princess and the Pirates": False,
    "OP18: The Dominance of God Release Event Cards": False, "Illumineer's Quest: The Great Hunny Rescue": False,
    "Riftbound Judge Promotional Cards": False, "Blister Exclusives": False, "Secret Lair Drop": False, "Mastery Pack Assassin": False,
}


def test_rule_on_real_names():
    for name, main in NAMES.items():
        assert main_set(name, 200, 3) is main, name
    assert not main_set("Radiance", 99, 3) and not main_set("Radiance", 200, 0)


async def _game(db):
    g = await db.get(Game, "lorcana")
    if g is None:
        db.add(Game(id="lorcana", name="Lorcana", catalog_source="tcgcsv", price_source="tcgcsv", enabled=True))
    else:
        g.enabled = True
    sets = [("s1", "Uno", "2026-01-10"), ("s2", "Dos", "2026-05-10"), ("s3", "Tres", "2026-09-10"), ("s4", "Cuatro", "2026-12-20"),
            ("q1", "Illumineer's Quest: X", "2026-12-25"), ("s5", "Cinco", "2027-01-20"), ("s6", "Seis", "2027-06-01")]
    for n, (code, name, rel) in enumerate(sets):
        db.add(CardSet(id=f"lorcana:{code}", game_id="lorcana", code=code, name=name, released_at=rel, slug=f"lorcana/{code}"))
        db.add_all([Card(id=f"lorcana:{code}:{i}", game_id="lorcana", set_id=f"lorcana:{code}", collector_number=str(i), name_en=f"C{i}")
                    for i in range(100)])
        db.add(CatalogProduct(id=f"tcg:{code}", tcgplayer_id=990000 + n, game_id="lorcana", set_id=f"lorcana:{code}", name=f"{name} Booster Box"))
    await db.commit()


async def test_pick_preorder_pins_hides_and_home(db, client, anon):
    await _game(db)
    today = date(2027, 1, 1)
    codes = lambda rows: [(r["code"], r["badge"]) for r in rows]  # noqa: E731
    assert codes(await newest_sets.pick(db, "lorcana", today)) == [("s4", "nuevo"), ("s3", None), ("s2", None)]   # quest skipped, s5 not in stock
    # a sealed product of s5 in stock → «Preventa» first
    r = await client.post("/api/v1/skus", json={"source": "catalog_product", "catalog_product_id": "tcg:s5", "shelf_price_cents": 300000, "quantity": 2})
    assert r.status_code == 201, r.text
    assert codes(await newest_sets.pick(db, "lorcana", today))[0] == ("s5", "preventa")
    # owner pins the quest and hides s3
    r = await client.put("/api/v1/admin/menu-sets/lorcana", json={"pin": ["lorcana:q1"], "hide": ["lorcana:s3"]})
    assert r.status_code == 200 and codes(r.json()["picks"]) == [("s5", "preventa"), ("q1", "nuevo"), ("s4", "nuevo"), ("s2", None)]
    ms = (await client.get("/api/v1/admin/menu-sets")).json()
    lor = next(g for g in ms["games"] if g["game_id"] == "lorcana")
    assert lor["pin"] == ["lorcana:q1"] and lor["hide"] == ["lorcana:s3"] and lor["recent"][0]["code"] == "s6"
    home = (await anon.get("/api/v1/public/shop/home")).json()
    assert [s["code"] for s in home["newest_sets"]["lorcana"]] == ["s5", "q1", "s4", "s2"]
    assert home["newest_sets"]["lorcana"][0]["slug"] == "lorcana/s5"
