"""E11 task 1: treatments, print groups and set symbols."""
import json

import httpx

from app.catalog import set_icons
from app.catalog.scryfall_sync import apply_bulk
from app.catalog.treatments import coverage, identity, refresh, scryfall_treatment, split_name
from app.config import settings
from app.models.card import Card
from app.models.game import CardSet, Game


def test_split_name_known_words_only():
    assert split_name("riftbound", "Kai'Sa - Daughter of the Void (Alternate Art)") == ("Kai'Sa - Daughter of the Void", ["Alternate Art"])
    assert split_name("riftbound", "Jinx - Loose Cannon (Overnumbered) (Signature)") == ("Jinx - Loose Cannon", ["Overnumbered", "Signature"])
    assert split_name("fab", "Command and Conquer (Red)") == ("Command and Conquer (Red)", [])          # pitch is the card
    assert split_name("fab", "Enlightened Strike (Red) (Extended Art)") == ("Enlightened Strike (Red)", ["Extended Art"])
    assert split_name("swu", "Darth Vader - Dark Lord of the Sith (Hyperspace Foil)") == ("Darth Vader - Dark Lord of the Sith", ["Hyperspace"])
    assert split_name("yugioh", "Dark Magician (Quarter Century Secret Rare)") == ("Dark Magician", ["Quarter Century Secret Rare"])
    assert split_name("yugioh", "Ash Blossom & Joyous Spring (PCR)") == ("Ash Blossom & Joyous Spring", ["Prismatic Collector's Rare"])
    assert split_name("onepiece", "Trafalgar Law (Parallel)") == ("Trafalgar Law", ["Parallel"])
    assert split_name("onepiece", "Galdino (Bentham)") == ("Galdino (Bentham)", [])                      # unknown: kept
    assert split_name("lorcana", "Elsa - Spirit of Winter (Enchanted)") == ("Elsa - Spirit of Winter", ["Enchanted"])
    assert split_name("lorcana", "Stitch - Rock Star (Foil)") == ("Stitch - Rock Star", [])            # finish word dropped
    assert split_name("pokemon", "Umbreon ex (Poke Ball Pattern)") == ("Umbreon ex", ["Poké Ball Pattern"])


def test_identity_groups():
    a = identity("riftbound", "Kai'Sa - Daughter of the Void", None)
    b = identity("riftbound", "Kai'Sa - Daughter of the Void (Alternate Art)", None)
    assert a["print_group"] == b["print_group"] == "riftbound:kai sa daughter of the void"
    assert (a["treatment"], b["treatment"], json.loads(b["treatment_tags"])) == (None, "Alternate Art", ["alternate_art"])
    assert identity("fab", "Snatch (Red)", None)["print_group"] != identity("fab", "Snatch (Blue)", None)["print_group"]
    # Pokémon: same name, different card → different group; same card in another set → same group
    att = lambda a: json.dumps({"ext": {"HP": "70", "Attack1": a}})  # noqa: E731
    p1 = identity("pokemon", "Pikachu", att("[LC] Thundershock (20)\r\n<br>Flip a coin."))
    p2 = identity("pokemon", "Pikachu", att("[LCC] Volt Tackle (80)"))
    p3 = identity("pokemon", "Pikachu (Cosmos Holo)", att("[LC] Thundershock (20)<br> Flip a coin."))
    assert p1["print_group"] != p2["print_group"] and p1["print_group"] == p3["print_group"]
    assert p3["treatment"] == "Cosmos Holo"


def test_scryfall_treatment():
    assert scryfall_treatment({"frame_effects": ["showcase"], "promo_types": ["textured"]}) == ["Showcase", "Textured Foil"]
    assert scryfall_treatment({"border_color": "borderless", "frame_effects": ["etched", "inverted"]}) == ["Borderless"]
    assert scryfall_treatment({"lang": "ph", "frame_effects": ["showcase"]}) == ["Showcase", "Phyrexian"]
    assert scryfall_treatment({"full_art": True, "type_line": "Basic Land — Forest"}) == []
    assert identity("mtg", "Sheoldred", None, oracle_id="abc", scryfall={"frame_effects": ["showcase"]}) == \
        {"treatment": "Showcase", "treatment_tags": '["showcase"]', "print_group": "mtg:abc"}


async def test_scryfall_sync_and_refresh(db):
    if await db.get(Game, "mtg") is None:
        db.add(Game(id="mtg", name="Magic", catalog_source="scryfall", price_source="scryfall", tcgcsv_category_id=1))
    if await db.get(Game, "riftbound") is None:
        db.add(Game(id="riftbound", name="Riftbound", catalog_source="tcgcsv", price_source="tcgcsv"))
    db.add_all([CardSet(id="mtg:e11", game_id="mtg", code="e11", name="E11"),
                CardSet(id="riftbound:e11", game_id="riftbound", code="e11", name="E11")])
    db.add_all([Card(id="mtg:e11:1", game_id="mtg", set_id="mtg:e11", collector_number="1", name_en="Sheoldred"),
                Card(id="mtg:e11:2", game_id="mtg", set_id="mtg:e11", collector_number="2", name_en="Sheoldred"),
                Card(id="riftbound:e11:1", game_id="riftbound", set_id="riftbound:e11", collector_number="1", name_en="Viktor (Alternate Art)")])
    await db.commit()
    bulk = [{"set": "e11", "collector_number": "1", "name": "Sheoldred", "oracle_id": "or-1", "prices": {}},
            {"set": "e11", "collector_number": "2", "name": "Sheoldred", "oracle_id": "or-1",
             "frame_effects": ["showcase"], "promo_types": ["textured"], "prices": {}}]
    s = await apply_bulk(db, bulk)
    await db.commit()
    assert s["looks_changed"] == 2
    db.expire_all()
    c1, c2 = await db.get(Card, "mtg:e11:1"), await db.get(Card, "mtg:e11:2")
    assert c1.print_group == c2.print_group == "mtg:or-1" and c2.treatment == "Showcase · Textured Foil"
    assert (await apply_bulk(db, bulk))["looks_changed"] == 0                   # unchanged → no writes
    changed = await refresh(db, ["riftbound"])
    await db.commit()
    assert changed["riftbound"] >= 1
    db.expire_all()
    v = await db.get(Card, "riftbound:e11:1")
    assert (v.print_group, v.treatment) == ("riftbound:viktor", "Alternate Art")
    assert (await refresh(db, ["riftbound"])) == {}
    assert (await coverage(db))["mtg"]["groups_with_reprints"] >= 1


SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><path d="M0 0h10v10z"/></svg>'


async def test_set_icons_sync_and_endpoint(db, anon, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    if await db.get(Game, "mtg") is None:
        db.add(Game(id="mtg", name="Magic", catalog_source="scryfall", price_source="scryfall", tcgcsv_category_id=1))
    db.add_all([CardSet(id="mtg:dmu", game_id="mtg", code="dmu", name="Dominaria United"),
                CardSet(id="mtg:pdmu", game_id="mtg", code="pdmu", name="Dominaria United Promos"),
                CardSet(id="mtg:bad", game_id="mtg", code="bad", name="Broken")])
    await db.commit()
    calls = []

    def handler(req: httpx.Request):
        calls.append(str(req.url))
        if req.url.path == "/sets":
            return httpx.Response(200, json={"data": [
                {"code": "dmu", "icon_svg_uri": "https://svgs.scryfall.io/sets/dmu.svg?1"},
                {"code": "pdmu", "icon_svg_uri": "https://svgs.scryfall.io/sets/dmu.svg?1"},
                {"code": "bad", "icon_svg_uri": "https://svgs.scryfall.io/sets/bad.svg?1"}]})
        if req.url.path.endswith("dmu.svg"):
            return httpx.Response(200, content=SVG)
        return httpx.Response(200, content=b"<html>nope</html>")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        s = await set_icons.sync(db, client, pause=0)
        await db.commit()
        assert {k: s[k] for k in ("linked", "downloaded", "failed")} == {"linked": 3, "downloaded": 1, "failed": 1}
        assert sum("dmu.svg" in c for c in calls) == 1                      # shared symbol fetched once
        calls.clear()
        s2 = await set_icons.sync(db, client, pause=0)
        assert s2["downloaded"] == 0 and [c for c in calls if "dmu" in c] == []
    assert (await db.get(CardSet, "mtg:pdmu")).icon_path == "dmu"
    r = await anon.get("/api/v1/public/catalog/set-icons/dmu.svg")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml") and r.content == SVG
    assert "default-src 'none'" in r.headers["content-security-policy"]
    for bad in ("bad", "..%2Fstore", "DMU", "x" * 50):
        assert (await anon.get(f"/api/v1/public/catalog/set-icons/{bad}.svg")).status_code == 404


async def test_printings_endpoint(db, anon):
    if await db.get(Game, "riftbound") is None:
        db.add(Game(id="riftbound", name="Riftbound", catalog_source="tcgcsv", price_source="tcgcsv"))
    db.add_all([CardSet(id="riftbound:pr1", game_id="riftbound", code="pr1", name="Old", released_at="2025-01-01"),
                CardSet(id="riftbound:pr2", game_id="riftbound", code="pr2", name="New", released_at="2026-01-01")])
    db.add_all([Card(id="riftbound:pr1:1", game_id="riftbound", set_id="riftbound:pr1", collector_number="1", name_en="Teemo", print_group="riftbound:teemo"),
                Card(id="riftbound:pr2:1", game_id="riftbound", set_id="riftbound:pr2", collector_number="1", name_en="Teemo (Alternate Art)", print_group="riftbound:teemo", treatment="Alternate Art"),
                Card(id="riftbound:pr2:2", game_id="riftbound", set_id="riftbound:pr2", collector_number="2", name_en="Teemo Jr", print_group="riftbound:teemo jr")])
    await db.commit()
    g = await db.get(Game, "riftbound")
    g.enabled = True
    await db.commit()
    r = (await anon.get("/api/v1/public/catalog/printings", params={"card_id": "riftbound:pr1:1"})).json()
    assert r["total"] == 2 and [i["id"] for i in r["items"]] == ["riftbound:pr1:1", "riftbound:pr2:1"]   # selected first, Teemo Jr not
    assert r["items"][1]["treatment"] == "Alternate Art"
    assert (await anon.get("/api/v1/public/catalog/printings", params={"card_id": "nope"})).status_code == 404
