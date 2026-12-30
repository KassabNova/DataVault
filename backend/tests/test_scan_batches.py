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
    return {"status": "ok", "read": CodeRead(game_id, "OGN", n, "298", raw=[f"OGN·{n}/298"]), "card": object(), "ms": 7}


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
    assert await intake.recognize_pending(async_session, recognizer=fake, scorer=lambda card, g, refs: {c: 0.7 for c, _ in refs}) == 5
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


def test_decision_rule():
    from app.recognition.service import decide
    assert decide(False, [], {}, 0.56, 0.08) == ("review", None, ["no_code"])
    assert decide(True, [], {}, 0.56, 0.08) == ("review", None, ["code_not_found"])
    assert decide(True, ["a"], {"a": 0.69}, 0.56, 0.08) == ("accept", "a", [])
    assert decide(True, ["a"], {"a": 0.40}, 0.56, 0.08) == ("review", "a", ["image_mismatch"])           # misread code
    assert decide(True, ["a"], {"a": None}, 0.56, 0.08) == ("review", "a", ["image_unavailable"])
    assert decide(True, ["a", "b"], {"a": 0.70, "b": 0.66}, 0.56, 0.08) == ("review", "a", ["ambiguous_printing"])
    assert decide(True, ["a", "b"], {"a": 0.70, "b": 0.30}, 0.56, 0.08) == ("accept", "a", [])            # promo vs set printing


async def test_close_and_commit(client, db, folders):
    await _cards(db)
    b = (await client.post("/api/v1/scan-batches", json={"game_id": "riftbound", "condition": "NM", "expected_count": 3})).json()
    for i, body in enumerate([b"168", b"168", b"two", b"999"]):
        (folders / f"s{i}.jpg").write_bytes(body)
    await intake.collect(async_session, stable=False)
    await intake.recognize_pending(async_session, recognizer=fake, scorer=lambda card, g, refs: {c: 0.7 for c, _ in refs})
    items = {i["original_name"]: i for i in (await client.get(f"/api/v1/scan-batches/{b['id']}")).json()["items"]}
    r = await client.post(f"/api/v1/scan-batches/{b['id']}/close", json={})
    assert r.status_code == 409 and len(r.json()["detail"]["problems"]) == 2      # double feed + unchosen card
    await client.patch(f"/api/v1/scan-batches/{b['id']}/items/{items['s2.jpg']['id']}", json={"removed": True})   # pulled out, rescanned later
    await client.patch(f"/api/v1/scan-batches/{b['id']}/items/{items['s3.jpg']['id']}", json={"card_id": "riftbound:origins:172/298", "condition": "LP"})
    r = await client.post(f"/api/v1/scan-batches/{b['id']}/close", json={})
    assert r.status_code == 409 and "escanearon 4" in r.json()["detail"]["problems"][0]        # 3 loaded, 4 counted
    assert (await client.post(f"/api/v1/scan-batches/{b['id']}/commit")).status_code == 409   # not closed
    from app.models.scan_batch import ScanBatch
    sb = await db.get(ScanBatch, b["id"]); sb.expected_count = 4; await db.commit()
    assert (await client.post(f"/api/v1/scan-batches/{b['id']}/close", json={})).json()["status"] == "closed"
    c = (await client.post(f"/api/v1/scan-batches/{b['id']}/commit")).json()
    assert (c["cards"], c["skus"]) == (3, 2)
    skus = (await client.get("/api/v1/skus", params={"category": "single", "q": "Carta"})).json()
    rows = skus["items"] if isinstance(skus, dict) else skus
    got = sorted((s["name"].split(" · ")[0], s["condition"], s["quantity"]) for s in rows)
    assert got == [("Carta 168", "NM", 2), ("Carta 172", "LP", 1)]
    assert (await client.post(f"/api/v1/scan-batches/{b['id']}/commit")).status_code == 409   # once
    assert (await client.get("/api/v1/locations/health/invariant")).json()["ok"]


async def test_reject_changes_nothing(client, db, folders):
    await _cards(db)
    b = (await client.post("/api/v1/scan-batches", json={"game_id": "riftbound"})).json()
    (folders / "a.jpg").write_bytes(b"two")
    await intake.collect(async_session, stable=False)
    await intake.recognize_pending(async_session, recognizer=fake)
    r = (await client.post(f"/api/v1/scan-batches/{b['id']}/close", json={"reject": True})).json()
    assert r["status"] == "rejected" and r["problems"]


async def test_calibration_and_progress(client, db, folders):
    await _cards(db)
    b = (await client.post("/api/v1/scan-batches", json={"game_id": "riftbound", "kind": "initial_load"})).json()
    for i, body in enumerate([b"168", b"172", b"999"]):
        (folders / f"c{i}.jpg").write_bytes(body)
    await intake.collect(async_session, stable=False)
    await intake.recognize_pending(async_session, recognizer=fake, scorer=lambda card, g, refs: {c: 0.7 for c, _ in refs})
    items = {i["original_name"]: i for i in (await client.get(f"/api/v1/scan-batches/{b['id']}")).json()["items"]}
    unknown = items["c2.jpg"]
    assert (await client.post(f"/api/v1/scan-batches/{b['id']}/items/{unknown['id']}/label")).status_code == 409   # no card yet
    await client.patch(f"/api/v1/scan-batches/{b['id']}/items/{unknown['id']}", json={"card_id": "riftbound:origins:168/298"})
    r = (await client.post(f"/api/v1/scan-batches/{b['id']}/items/{unknown['id']}/label")).json()
    assert r["counts"] == {"riftbound": 1}
    await client.post(f"/api/v1/scan-batches/{b['id']}/items/{unknown['id']}/label")                 # same item twice: still one
    assert (await client.post(f"/api/v1/scan-batches/{b['id']}/close", json={})).json()["status"] == "closed"
    c = (await client.post(f"/api/v1/scan-batches/{b['id']}/commit", json={"calibration": True})).json()
    assert c["cards"] == 3 and c["labeled"] == 3
    p = (await client.get("/api/v1/scan-batches/progress")).json()
    assert p["initial_load"]["committed"] == 1 and p["initial_load"]["cards"] == 3 and p["initial_load"]["by_game"] == {"riftbound": 3}
    assert p["unfiled"] == 3 and p["stacks_needed_for_unfiled"] == 1 and p["calibration"] == {"riftbound": 3}
    files = list((folders.parent.parent / "recognition" / "calibration" / "riftbound").iterdir())
    assert len(files) == 3


async def test_import_calibration(db, tmp_path, monkeypatch):
    from app.recognition import calibration
    monkeypatch.setattr(settings, "data_dir", tmp_path / "data")
    await _cards(db)
    src = tmp_path / "in"
    src.mkdir()
    (src / "a.jpg").write_bytes(b"x")
    labels = {"_note": "x", "a.jpg": ["riftbound", "riftbound:origins:168/298"], "b.jpg": ["riftbound", "riftbound:origins:168/298"],
              "a2.jpg": ["riftbound", "riftbound:nope:1/1"]}
    (src / "a2.jpg").write_bytes(b"x")
    added, problems = await calibration.import_folder(db, src, labels)
    assert added == 1 and len(problems) == 2
    assert (await calibration.import_folder(db, src, {"a.jpg": labels["a.jpg"]}))[0] == 0    # re-run skips it


async def test_delete_calibration_sample(client, db, folders):
    await _cards(db)
    b = (await client.post("/api/v1/scan-batches", json={"game_id": "riftbound"})).json()
    (folders / "w.jpg").write_bytes(b"168")
    await intake.collect(async_session, stable=False)
    await intake.recognize_pending(async_session, recognizer=fake, scorer=lambda card, g, refs: {c: 0.7 for c, _ in refs})
    item = (await client.get(f"/api/v1/scan-batches/{b['id']}")).json()["items"][0]
    sid = (await client.post(f"/api/v1/scan-batches/{b['id']}/items/{item['id']}/label")).json()["id"]
    rows = (await client.get("/api/v1/scan-batches/calibration", params={"game": "riftbound"})).json()
    assert [r["id"] for r in rows] == [sid] and rows[0]["card_name"] == "Carta 168"
    assert (await client.get(rows[0]["image_url"])).status_code == 200
    f = folders.parent.parent / rows[0]["file"]
    assert f.exists()
    r = (await client.delete(f"/api/v1/scan-batches/calibration/{sid}")).json()
    assert r["counts"] == {} and not f.exists()
    assert (await client.delete(f"/api/v1/scan-batches/calibration/{sid}")).status_code == 404
    # the same item can be labeled again (with the right card) after a delete
    assert (await client.post(f"/api/v1/scan-batches/{b['id']}/items/{item['id']}/label")).status_code == 200
