"""E13 tasks 2a/2b: game attributes (cost), Scryfall-style search, set/product slugs."""
import json

from sqlalchemy import select

from app.catalog import attributes, slugs
from app.catalog.query import compile_query, parse
from app.models.card import Card
from app.models.game import CardSet, Game


def test_parse_tree():
    t = parse('t:creature (c:r or c:g) -o:"draw a card" bolt')
    assert t[0] == "and" and t[1][1][0] == "or" and t[1][2][0] == "not" and t[1][3][1].value == "bolt"
    assert parse('!"Lightning Bolt"')[1].exact and parse("pow>=8")[1].op == ">="


def test_cost_from_metadata():
    assert attributes.cost_from_metadata("pokemon", {"ext": {"HP": "120"}}) == 120
    assert attributes.cost_from_metadata("riftbound", {"energy_cost": "3"}) == 3
    assert attributes.cost_from_metadata("lorcana", json.dumps({"ext": {"CostInk": "5"}})) == 5
    assert attributes.cost_from_metadata("yugioh", {"ext": {"Level": "4"}}) is None
    assert attributes.cost_from_metadata("onepiece", {"ext": {"Cost": "x"}}) is None


def _meta(**kw):
    return json.dumps(kw)


async def _mtg(db):
    g = await db.get(Game, "mtg")
    if g is None:
        db.add(Game(id="mtg", name="Magic", catalog_source="scryfall", price_source="scryfall", enabled=True))
    else:
        g.enabled = True
    db.add_all([CardSet(id="mtg:qs1", game_id="mtg", code="qs1", name="Q1", released_at="2022-09-09"),
                CardSet(id="mtg:qs2", game_id="mtg", code="qs2", name="Q2", released_at="2015-01-01")])
    C = lambda n, **k: Card(id=f"mtg:{k.pop('s', 'qs1')}:{n}", game_id="mtg", set_id=f"mtg:{k.pop('ss', 'qs1')}", collector_number=str(n), **k)  # noqa: E731
    db.add_all([
        C(1, name_en="Sheoldred", colors='["B"]', card_type="Legendary Creature — Phyrexian Praetor", mana_cost="{2}{B}{B}", cost=4,
          rarity="mythic", treatment_tags='["showcase"]', metadata_=_meta(oracle_text="Deathtouch. Whenever you draw a card, you gain 2 life.",
          keywords=["Deathtouch"], color_identity=["B"], power="4", toughness="5", legal=["commander", "modern"], layout="normal")),
        C(2, name_en="Lightning Bolt", colors='["R"]', card_type="Instant", mana_cost="{R}", cost=1, rarity="common",
          metadata_=_meta(oracle_text="Lightning Bolt deals 3 damage to any target.", color_identity=["R"], legal=["modern"], layout="normal")),
        C(3, name_en="Expressive Iteration", colors='["R", "U"]', card_type="Sorcery", mana_cost="{U}{R}", cost=2, rarity="uncommon",
          metadata_=_meta(oracle_text="Look at the top three cards.", color_identity=["R", "U"], legal=["modern"], layout="normal")),
        C(4, name_en="Sol Ring", colors="[]", card_type="Artifact", mana_cost="{1}", cost=1, rarity="uncommon",
          metadata_=_meta(color_identity=[], legal=["commander"], layout="normal"), s="qs2", ss="qs2"),
        C(5, name_en="Delver of Secrets", colors='["U"]', card_type="Creature — Human Wizard", mana_cost="{U}", cost=1, rarity="common",
          metadata_=_meta(color_identity=["U"], power="1", toughness="1", legal=["modern"], layout="transform")),
    ])
    await db.commit()


async def _names(db, q):
    cond, unknown = compile_query(q, "mtg")
    rows = (await db.execute(select(Card.name_en).where(Card.set_id.in_(["mtg:qs1", "mtg:qs2"]), *([cond] if cond is not None else []))
                             .order_by(Card.name_en))).scalars().all()
    return rows, unknown


async def test_mtg_keywords(db):
    await _mtg(db)
    cases = {
        "c:b": ["Sheoldred"], "c:ur": ["Expressive Iteration"], "c:izzet": ["Expressive Iteration"], "c=u": ["Delver of Secrets"],
        "c<=ur": ["Delver of Secrets", "Expressive Iteration", "Lightning Bolt", "Sol Ring"], "c:c": ["Sol Ring"], "c:m": ["Expressive Iteration"],
        "c=2": ["Expressive Iteration"], "c:blue -c:red": ["Delver of Secrets"], "id<=izzet t:instant": ["Lightning Bolt"],
        "t:creature": ["Delver of Secrets", "Sheoldred"], "t:legend": ["Sheoldred"], 'o:"draw a card"': ["Sheoldred"],
        "o:~": ["Lightning Bolt"], "kw:deathtouch": ["Sheoldred"], "mv>=4": ["Sheoldred"], "mv:even": ["Expressive Iteration", "Sheoldred"],
        "m:BB": ["Sheoldred"], "m:{U}{R}": ["Expressive Iteration"], "pow>=4": ["Sheoldred"], "pow<tou": ["Sheoldred"],
        "r:mythic": ["Sheoldred"], "r>=rare": ["Sheoldred"], "s:qs2": ["Sol Ring"], "cn:2": ["Lightning Bolt"],
        "f:commander": ["Sheoldred", "Sol Ring"], "is:dfc": ["Delver of Secrets"], "is:showcase": ["Sheoldred"],
        "year<2020": ["Sol Ring"], "bolt": ["Lightning Bolt"], '!"sol ring"': ["Sol Ring"],
        "(c:r or c:b) -t:instant": ["Expressive Iteration", "Sheoldred"], "t:creature or t:artifact": ["Delver of Secrets", "Sheoldred", "Sol Ring"],
    }
    for q, want in cases.items():
        got, unknown = await _names(db, q)
        assert got == want and unknown == [], (q, got, unknown)
    got, unknown = await _names(db, "c:r art:foo is:etchedcolors")
    assert unknown == ["art:foo", "is:etchedcolors"] and "Lightning Bolt" in got


async def test_other_games_hp_and_colors(db):
    g = await db.get(Game, "pokemon")
    if g is None:
        db.add(Game(id="pokemon", name="Pokémon", catalog_source="tcgcsv", price_source="tcgcsv", enabled=True))
    db.add(CardSet(id="pokemon:qp", game_id="pokemon", code="qp", name="P"))
    db.add_all([Card(id="pokemon:qp:1", game_id="pokemon", set_id="pokemon:qp", collector_number="1", name_en="Charizard ex", colors='["Fire"]',
                     card_type="Stage 2", cost=330, rarity="Double Rare"),
                Card(id="pokemon:qp:2", game_id="pokemon", set_id="pokemon:qp", collector_number="2", name_en="Squirtle", colors='["Water"]',
                     card_type="Basic", cost=60, rarity="Common")])
    await db.commit()
    for q, want in {"hp>=100": ["Charizard ex"], "c:water": ["Squirtle"], "t:basic": ["Squirtle"], "r:double": ["Charizard ex"]}.items():
        cond, unknown = compile_query(q, "pokemon")
        got = (await db.execute(select(Card.name_en).where(Card.set_id == "pokemon:qp", cond))).scalars().all()
        assert got == want and not unknown, q
    assert attributes.for_game("pokemon")["cost"]["es"] == "PS"


async def test_shop_list_uses_syntax_and_product_slugs(client, anon, db):
    await _mtg(db)
    for cid in ("mtg:qs1:1", "mtg:qs1:2"):
        r = await client.post("/api/v1/skus", json={"source": "card", "card_id": cid, "condition": "NM", "language": "en", "finish": "foil",
                                                    "shelf_price_cents": 50000, "quantity": 1})
        await client.patch(f"/api/v1/skus/{r.json()['id']}", json={"available_online": True, "online_quantity": 1})
    d = (await anon.get("/api/v1/public/shop/cards", params={"q": "c:b is:foil price<600", "game": "mtg"})).json()
    assert [i["card_id"] for i in d["items"]] == ["mtg:qs1:1"] and d["unknown"] == []
    assert (await anon.get("/api/v1/public/shop/cards", params={"q": "bolt"})).json()["items"][0]["card_id"] == "mtg:qs1:2"
    p = (await client.post("/api/v1/skus", json={"category_id": "accessory", "name": "Playmat Sector Seven", "shelf_price_cents": 40000,
                                                 "quantity": 2, "available_online": True, "online_quantity": 2})).json()
    p2 = (await client.post("/api/v1/skus", json={"category_id": "accessory", "name": "Playmat Sector Seven", "shelf_price_cents": 40000,
                                                  "quantity": 2, "available_online": True, "online_quantity": 2})).json()
    await client.patch(f"/api/v1/skus/{p['id']}", json={"online_quantity": 2})
    got = (await anon.get("/api/v1/public/shop/products/by-slug", params={"slug": "accesorios/playmat-sector-seven"})).json()
    assert got["id"] == p["id"] and got["slug"] == "accesorios/playmat-sector-seven"
    from app.models.sku import Sku
    assert (await db.get(Sku, p2["id"])).slug == "accesorios/playmat-sector-seven-2"
    out = await slugs.fill_all(db)
    assert out["sets"] >= 2
    assert (await db.get(CardSet, "mtg:qs1")).slug == "mtg/qs1"


async def test_no_game_scope_uses_mtg_keys(db):
    await _mtg(db)
    for q, want in {"kw:deathtouch": ["Sheoldred"], "f:commander t:artifact": ["Sol Ring"], "c:izzet": ["Expressive Iteration"], "s:qs2": ["Sol Ring"]}.items():
        cond, unknown = compile_query(q, None)
        got = (await db.execute(select(Card.name_en).where(Card.set_id.in_(["mtg:qs1", "mtg:qs2"]), cond))).scalars().all()
        assert got == want and not unknown, q
