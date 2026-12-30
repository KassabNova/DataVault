"""E5 task 3: parsers on real RapidOCR output from the fi-8170 test scans (no OCR needed to run)."""
import pytest

from app.recognition.code import parse


@pytest.mark.parametrize("lines,expect", [
    (["“Bo0.", "KudosProductions·C2025RGI", "OGN·168/298"], ("OGN", "168", "298")),
    (["\"Bo0.", "0GN·168/298", "KudosProductions·2025RG["], ("OGN", "168", "298")),      # O read as 0 in the set code
    (["A: Buy a new boat.", "UNL·126/219", "KudosProductions·C2026RG1"], ("UNL", "126", "219")),
    (["SixMoreVodka·2025RGI", "OGN·175/298"], ("OGN", "175", "298")),
    (["OGN • 17S/298"], ("OGN", "175", "298")),                                        # S read for 5
    (["SFD · 012*/221"], ("SFD", "012*", "221")),                                       # signature variant
])
def test_riftbound(lines, expect):
    r = parse("riftbound", lines)
    assert (r.set_code, r.number, r.total) == expect


@pytest.mark.parametrize("lines,expect", [
    (["C0249", "EOE·EN", "HARDY FOWLER"], ("C", "0249", "EOE", "en")),
    (["L", "0267", "EOE·EN ALAYNADANNER"], ("L", "0267", "EOE", "en")),
    (["0271", "EOE·ENSERGEYGLUSHAKOV"], (None, "0271", "EOE", "en")),
    (["T0008", "T", "EOE·EN JORGEJACINTO"], ("T", "0008", "EOE", "en")),
    (["shuffle.", "T0001", "TM", "&2025WizardsoftheCoast", "EOE·ENIGORGRECHANYI"], ("T", "0001", "EOE", "en")),
    (["R 0123", "DSK • SP JUAN"], ("R", "0123", "DSK", "es")),
    (["U0045", "OTJ·JP"], ("U", "0045", "OTJ", "ja")),
])
def test_mtg(lines, expect):
    r = parse("mtg", lines)
    assert (r.rarity, r.number, r.set_code, r.language) == expect


def test_pokemon_and_nothing():
    assert (parse("pokemon", ["Illus. Ryota", "168/198 ◆"]).number, parse("pokemon", ["168/198"]).total) == ("168", "198")
    assert not parse("mtg", ["Wurmwall Sweeper"]).found and not parse("riftbound", ["Kudos"]).found


async def test_lookup(db):
    from app.models.card import Card
    from app.models.game import CardSet
    from app.recognition.code import CodeRead, lookup
    for sid, game in (("riftbound:origins", "riftbound"), ("riftbound:unleashed", "riftbound"), ("mtg:eoe", "mtg"), ("mtg:teoe", "mtg")):
        if await db.get(CardSet, sid) is None:
            db.add(CardSet(id=sid, game_id=game, name=sid, code=sid.split(":")[1]))
    db.add_all([Card(id="riftbound:origins:168/298", game_id="riftbound", set_id="riftbound:origins", collector_number="168/298", name_en="Fight or Flight"),
                Card(id="riftbound:unleashed:126/219", game_id="riftbound", set_id="riftbound:unleashed", collector_number="126/219", name_en="Megatusk"),
                Card(id="mtg:eoe:249", game_id="mtg", set_id="mtg:eoe", collector_number="249", name_en="Wurmwall Sweeper"),
                Card(id="mtg:teoe:8", game_id="mtg", set_id="mtg:teoe", collector_number="8", name_en="Lander")])
    await db.flush()
    assert await lookup(db, parse("riftbound", ["OGN·168/298"])) == ["riftbound:origins:168/298"]
    assert await lookup(db, parse("riftbound", ["UNL·126/219"])) == ["riftbound:unleashed:126/219"]   # set code not in the alias table → number/total
    assert await lookup(db, parse("mtg", ["C0249", "EOE·EN"])) == ["mtg:eoe:249"]
    assert await lookup(db, parse("mtg", ["T0008", "EOE·EN"])) == ["mtg:teoe:8"]                      # token set
    assert await lookup(db, CodeRead("mtg", "EOE", "0999")) == []
