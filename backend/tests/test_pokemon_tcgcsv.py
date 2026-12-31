"""D13 / E0 task 9: Pokémon catalog and prices from TCGCSV (real rows from SV 151, group 23237)."""
import csv
import json
from pathlib import Path

from sqlalchemy import select

from app.catalog.tcgcsv_apply import TcgcsvApplier, clean_name, finish_of
from app.models.card import Card
from app.models.catalog import CatalogProduct, CurrentPrice
from app.models.game import Game
from app.recognition.code import lookup, parse
from app.tcgcsv.parse import Group

ROWS = list(csv.DictReader((Path(__file__).parent / "fixtures" / "tcgcsv" / "pokemon" / "23237-sample.csv").open()))


async def _game(db):
    g = await db.get(Game, "pokemon")
    if g is None:
        g = Game(id="pokemon", name="Pokémon", tcgcsv_category_id=3)
        db.add(g)
    g.catalog_source, g.price_source, g.enabled = "tcgcsv", "tcgcsv", True
    await db.commit()
    return g


def test_name_and_finishes():
    assert clean_name({"name": "Squirtle - 007/165", "extNumber": "007/165"}) == "Squirtle"
    assert clean_name({"name": "Rigid Band", "extNumber": "165/165"}) == "Rigid Band"
    assert [finish_of(x, True) for x in ("Normal", "Holofoil", "Reverse Holofoil")] == ["normal", "foil", "reverse"]


async def test_pokemon_group_from_tcgcsv(db):
    game = await _game(db)
    g = Group(group_id=23237, name="SV: Scarlet & Violet 151", abbreviation="MEW", is_supplemental=False, published_on="2023-09-22", modified_on=None)
    ap = TcgcsvApplier()
    await ap.apply_groups(db, game, [g])
    stats = await ap.apply_products(db, game, g, [dict(r) for r in ROWS], "2026-12-30")
    await db.commit()
    assert stats["cards_added"] >= 4 and stats["sealed_added"] >= 1
    sq = (await db.execute(select(Card).where(Card.game_id == "pokemon", Card.collector_number == "007/165"))).scalar_one()
    assert sq.name_en == "Squirtle" and sq.card_type == "Basic" and json.loads(sq.colors) == ["Water"]
    assert sq.print_group.startswith("pokemon:squirtle:") and sq.treatment is None   # E11
    meta = json.loads(sq.metadata_)
    assert meta["ext"]["HP"] == "60" and meta["tcgplayer_url"].startswith("https://")
    fins = {p.finish for p in (await db.execute(select(CurrentPrice).where(CurrentPrice.subject_id == sq.id))).scalars()}
    assert fins == {"normal", "reverse"}
    assert (await db.execute(select(CatalogProduct).where(CatalogProduct.game_id == "pokemon"))).scalars().first() is not None
    # the code reader finds it from what's printed on the card
    assert await lookup(db, parse("pokemon", ["007/165"])) == [sq.id]
    assert await lookup(db, parse("pokemon", ["7/165"])) == [sq.id]


def test_other_games_fields_and_editions():
    import json as _j
    from app.catalog.tcgcsv_apply import _card_fields
    lor = _card_fields({"name": "Pete - Made by the Vine", "extCardType": "Character", "extInkType": "Emerald",
                        "extClassification": "Floodborn;Vineling", "extCostInk": "3", "url": "https://x"}, "lorcana")
    assert lor["card_type"] == "Character" and _j.loads(lor["colors"]) == ["Emerald"] and _j.loads(lor["subtypes"]) == ["Floodborn", "Vineling"]
    assert _j.loads(lor["metadata_"])["ext"]["CostInk"] == "3"
    op = _card_fields({"name": "Monkey.D.Luffy", "extCardType": "Leader", "extColor": "Red;Black", "extSubtypes": "Straw Hat Crew"}, "onepiece")
    assert _j.loads(op["colors"]) == ["Red", "Black"]
    ygo = _card_fields({"name": "Aqua Madoor", "extCardType": "Normal Monster", "extAttribute": "WATER", "extMonsterType": "Spellcaster"}, "yugioh")
    assert _j.loads(ygo["colors"]) == ["WATER"] and _j.loads(ygo["subtypes"]) == ["Spellcaster"]
    assert [finish_of(x, True) for x in ("1st Edition", "Unlimited", "Limited", "Cold Foil", "Holofoil", "", "Rainbow Foil",
                                         "1st Edition Rainbow Foil", "Unlimited Edition Rainbow Foil", "1st Edition Cold Foil",
                                         "1st Edition Normal", "Unlimited Holofoil", "1st Edition Holofoil", "Reverse Holofoil", "Foil")] == \
        ["first", "normal", "limited", "cold", "foil", "normal", "rainbow", "first_rainbow", "rainbow", "first_cold", "first",
         "foil", "first_foil", "reverse", "foil"]
