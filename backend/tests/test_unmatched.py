"""«Emparejar»: MTG TCGCSV singles with no catalog card are listed by kind, matched or ignored, and a match survives
the Scryfall sync."""
from datetime import datetime

from sqlalchemy import select

from app.catalog.scryfall_sync import apply_bulk
from app.catalog.tcgcsv_apply import TcgcsvApplier
from app.catalog.unmatched import base_name, kind_of
from app.models.card import Card
from app.models.catalog import CurrentPrice, TcgcsvUnmatched
from app.models.game import Game
from app.tcgcsv.parse import Group
from tests.test_scryfall_sync import BULK, _mtg

G = Group(group_id=777, name="Edge of Eternities", abbreviation="EOE", is_supplemental=False, published_on=None, modified_on=None)


def row(pid, name, num, market="1.00", rarity="C"):
    return {"productId": str(pid), "name": name, "cleanName": name, "subTypeName": "Normal", "extNumber": num,
            "extRarity": rarity, "lowPrice": "", "midPrice": "", "highPrice": "", "marketPrice": market,
            "imageUrl": "", "url": "", "groupId": "777"}


ROWS = [row(1001, "Carta 1", "1"), row(5001, "Carta 3 (Borderless)", "3"), row(5002, "Soldier Token", "T1"),
        row(5003, "Carta 1 Art Card", "A1"), row(5004, "Carta rara", "", rarity="P")]


def test_kind_and_base_name():
    assert [kind_of(r["name"], r["extNumber"]) for r in ROWS[1:]] == ["other", "token", "art", "no_number"]
    assert kind_of("Ajani Emblem", "E1") == "token" and kind_of("Liliana Theme Card", "3") == "helper"
    assert kind_of("Magic Minigame: Mimic Match", "4") == "helper"
    assert base_name("Sol Ring (Borderless) [Foil]") == "sol ring"


async def _apply(db, rows=ROWS):
    game = await db.get(Game, "mtg")
    ap = TcgcsvApplier()
    await ap.apply_groups(db, game, [G])
    stats = await ap.apply_products(db, game, G, rows, "2026-12-29")
    await db.commit()
    return stats


async def test_list_match_ignore_and_survives_scryfall(db, client):
    await _mtg(db)
    await apply_bulk(db, BULK, datetime.utcnow())      # card 3 is a token layout: Scryfall gives it no TCGplayer id
    await db.commit()
    assert (await _apply(db))["singles_unmatched"] == 4
    r = (await client.get("/api/v1/admin/unmatched")).json()
    assert r["counts"]["open"] == {"other": 1, "art": 1, "token": 1, "helper": 0, "no_number": 1} and r["total"] == 1
    it = r["items"][0]
    assert it["tcgplayer_id"] == 5001 and it["set_id"] == "mtg:eoe" and it["candidates"][0]["id"] == "mtg:eoe:3"
    assert (await client.get("/api/v1/admin/unmatched?kind=all")).json()["total"] == 4
    games = {g["id"]: g for g in (await client.get("/api/v1/admin/games")).json()}
    assert games["mtg"]["unmatched"]["open"]["other"] == 1

    assert (await client.post("/api/v1/admin/unmatched/5001/match", json={"card_id": "mtg:eoe:1"})).status_code == 409  # has an id
    m = await client.post("/api/v1/admin/unmatched/5001/match", json={"card_id": "mtg:eoe:3"})
    assert m.status_code == 200 and m.json()["status"] == "matched" and m.json()["decided_by"] == "Test Owner"
    assert (await client.post("/api/v1/admin/unmatched/5002/status", json={"status": "ignored"})).json()["status"] == "ignored"

    # the next TCGCSV sync prices the card, and keeps both decisions
    assert (await _apply(db))["singles_unmatched"] == 3           # the ignored one still has no card
    db.expire_all()
    price = (await db.execute(select(CurrentPrice).where(CurrentPrice.subject_id == "mtg:eoe:3",
                                                         CurrentPrice.source == "tcgcsv"))).scalar_one()
    assert price.market_cents == 100
    assert (await db.get(TcgcsvUnmatched, 5001)).status == "matched" and (await db.get(TcgcsvUnmatched, 5002)).status == "ignored"
    # the Scryfall sync (no id for card 3) keeps the manual one
    await apply_bulk(db, BULK, datetime.utcnow())
    await db.commit()
    db.expire_all()
    assert (await db.get(Card, "mtg:eoe:3")).tcgplayer_id == 5001

    # undo: the card loses the id, the row is open again
    assert (await client.post("/api/v1/admin/unmatched/5001/status", json={"status": "open"})).json()["status"] == "open"
    db.expire_all()
    assert (await db.get(Card, "mtg:eoe:3")).tcgplayer_id is None
    # a product that left the file is dropped from the list
    await _apply(db, ROWS[:2])
    db.expire_all()
    assert await db.get(TcgcsvUnmatched, 5003) is None and await db.get(TcgcsvUnmatched, 5001) is not None


async def test_rebuild_from_files(db, client, tmp_path, monkeypatch):
    import csv
    import io
    from app.config import settings
    await _mtg(db)
    await apply_bulk(db, BULK, datetime.utcnow())
    await db.commit()
    d = tmp_path / "tcgcsv" / "current" / "mtg"
    d.mkdir(parents=True)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(ROWS[0]))
    w.writeheader()
    w.writerows(ROWS)
    (d / "777.csv").write_text(buf.getvalue())
    (d / "Groups.csv").write_text("groupId\n777\n")
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    r = (await client.post("/api/v1/admin/unmatched/rebuild")).json()
    assert r["files"] == 1 and sum(r["open"].values()) == 4
