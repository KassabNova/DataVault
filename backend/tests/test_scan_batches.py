"""E5 task 9: scanner folder → open batch → recognized items; restart-safe; unassigned files."""
import pytest

from app.config import settings
from app.database import async_session
from app.recognition import intake
from app.recognition.code import CodeRead


@pytest.fixture
def folders(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    (tmp_path / "scans" / "incoming").mkdir(parents=True)
    return tmp_path / "scans" / "incoming"


def fake(path, game_id):
    n = path.read_bytes().decode()
    if n == "back":
        return {"status": "card_back", "ms": 5}
    if n == "two":
        return {"status": "multiple_cards", "notes": ["2 objetos"], "ms": 5}
    return {"status": "ok", "read": CodeRead(game_id, "OGN", n, "298", raw=[f"OGN·{n}/298"]), "ms": 7}


async def _cards(db):
    from app.models.card import Card
    from app.models.game import CardSet, Game
    if await db.get(Game, "riftbound") is None:
        db.add(Game(id="riftbound", name="Riftbound"))
    if await db.get(CardSet, "riftbound:origins") is None:
        db.add(CardSet(id="riftbound:origins", game_id="riftbound", name="Origins", code="origins"))
    db.add_all([Card(id=f"riftbound:origins:{n}/298", game_id="riftbound", set_id="riftbound:origins", collector_number=f"{n}/298", name_en=f"Carta {n}")
                for n in (168, 172)])
    await db.commit()


async def test_batch_flow(client, db, folders):
    await _cards(db)
    (folders / "early.jpg").write_bytes(b"168")                        # no batch open yet → unassigned
    await intake.collect(async_session, stable=False)
    assert (await client.get("/api/v1/scan-batches")).json()["unassigned_files"] == 1
    b = (await client.post("/api/v1/scan-batches", json={"game_id": "riftbound", "condition": "LP", "language": "es", "expected_count": 4})).json()
    r2 = await client.post("/api/v1/scan-batches", json={"game_id": "riftbound"})
    assert r2.status_code == 409, r2.text   # one open batch
    for i, body in enumerate([b"168", b"back", b"172", b"two", b"999"]):
        (folders / f"scan_{i:04d}.jpg").write_bytes(body)
    (folders / "notes.pdf").write_bytes(b"x")
    # first poll only records sizes; the second takes the files (stable size)
    assert await intake.collect(async_session) == 0
    assert await intake.collect(async_session) == 6
    assert not list(folders.iterdir())
    # "restart": nothing recognized yet; a new process just carries on from the database
    assert await intake.recognize_pending(async_session, recognizer=fake) == 5
    d = (await client.get(f"/api/v1/scan-batches/{b['id']}")).json()
    items = {i["original_name"]: i for i in d["items"]}
    assert [i["seq"] for i in d["items"]] == [1, 2, 3, 4, 5, 6]
    assert items["scan_0000.jpg"]["card_id"] == "riftbound:origins:168/298" and items["scan_0000.jpg"]["decision"] == "accept"
    assert items["scan_0000.jpg"]["condition"] == "LP" and items["scan_0000.jpg"]["language"] == "es"   # batch defaults
    assert items["scan_0001.jpg"]["status"] == "card_back" and items["scan_0003.jpg"]["status"] == "multiple_cards"
    assert items["scan_0004.jpg"]["decision"] == "review" and items["scan_0004.jpg"]["card_id"] is None   # 999 not in catalog
    assert items["notes.pdf"]["status"] == "unreadable"
    assert d["counts"] == {"files": 6, "cards": 3, "pending": 0, "accept": 2, "review": 1, "problems": 1, "removed": 0}
    # staff fixes the unknown one and pulls one card out
    fix = (await client.patch(f"/api/v1/scan-batches/{b['id']}/items/{items['scan_0004.jpg']['id']}", json={"card_id": "riftbound:origins:172/298", "condition": "MP"})).json()
    assert fix["decision"] == "accept" and fix["condition"] == "MP"
    assert (await client.patch(f"/api/v1/scan-batches/{b['id']}/items/{items['scan_0002.jpg']['id']}", json={"card_id": "mtg:eoe:249"})).status_code == 422
    await client.patch(f"/api/v1/scan-batches/{b['id']}/items/{items['scan_0002.jpg']['id']}", json={"removed": True})
    c = (await client.get(f"/api/v1/scan-batches/{b['id']}")).json()["counts"]
    assert (c["accept"], c["removed"]) == (2, 1)
    # image served only for the batch's own files; polling with after= returns only new items
    assert (await client.get(items["scan_0000.jpg"]["image_url"])).status_code == 200
    assert (await client.get(f"/api/v1/scan-batches/{b['id']}?after=6")).json()["items"] == []
    assert (await client.post(f"/api/v1/scan-batches/{b['id']}/cancel")).json()["status"] == "cancelled"
    assert (await client.patch(f"/api/v1/scan-batches/{b['id']}/items/{items['scan_0000.jpg']['id']}", json={"removed": True})).status_code == 409


async def test_staff_only(anon):
    assert (await anon.get("/api/v1/scan-batches")).status_code == 401
