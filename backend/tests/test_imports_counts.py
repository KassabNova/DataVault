"""E6 tasks 5–6: CSV import and stock counts."""
from pathlib import Path

import pytest
from sqlalchemy import text

from app.imports import csv_inventory as imp

FIX = Path(__file__).parent / "fixtures" / "imports"


@pytest.fixture
async def mtg_cards(db):
    await db.execute(text("INSERT OR IGNORE INTO game (id, name) VALUES ('mtg', 'Magic')"))
    for sid, code, name in (("mtg:tst", "tst", "Test Set"), ("mtg:oth", "oth", "Other Set")):
        await db.execute(text("INSERT INTO card_set (id, game_id, code, name) VALUES (:i, 'mtg', :c, :n)"), {"i": sid, "c": code, "n": name})
    for cid, sid, num, name, tcg in (("mtg:tst:1", "mtg:tst", "1", "Lightning Bolt", 777001),
                                     ("mtg:tst:2", "mtg:tst", "2", "Counterspell", 777002),
                                     ("mtg:tst:3", "mtg:tst", "3", "Shock", None),
                                     ("mtg:oth:5", "mtg:oth", "5", "Shock", None)):
        await db.execute(text("INSERT INTO card (id, game_id, set_id, collector_number, name_en, tcgplayer_id, created_at, updated_at) "
                              "VALUES (:i, 'mtg', :s, :n, :name, :t, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"),
                         {"i": cid, "s": sid, "n": num, "name": name, "t": tcg})
    await db.commit()


def test_detects_every_format():
    for name, fmt in (("manabox", "manabox"), ("tcgplayer", "tcgplayer"), ("moxfield", "moxfield"),
                      ("delver", "delver"), ("store", "store"), ("store_sealed", "store_sealed")):
        got, rows = imp.parse((FIX / f"{name}.csv").read_text())
        assert got == fmt and rows, name
    with pytest.raises(imp.CsvImportError):
        imp.parse("foo,bar\n1,2\n")


def test_normalization():
    _, rows = imp.parse((FIX / "manabox.csv").read_text())
    assert [(r["condition"], r["finish"], r["language"], r["quantity"]) for r in rows[:3]] == \
        [("NM", "normal", "en", 4), ("LP", "foil", "en", 1), ("NM", "normal", "ja", 2)]
    assert rows[0]["cost_cents"] is None  # USD purchase prices are not used
    _, tcg = imp.parse((FIX / "tcgplayer.csv").read_text())
    assert (tcg[1]["condition"], tcg[1]["finish"], tcg[1]["game"]) == ("LP", "foil", "mtg")
    _, store = imp.parse((FIX / "store.csv").read_text())
    assert store[0]["price_cents"] == 2500 and store[0]["cost_cents"] == 1000
    assert store[3]["status"] == "error" and "condición" in store[3]["error"]


@pytest.mark.parametrize("name", ["manabox", "tcgplayer", "moxfield", "delver"])
async def test_formats_match_cards(name, mtg_cards, client):
    b = (await client.post("/api/v1/imports", files={"file": (f"{name}.csv", (FIX / f"{name}.csv").read_bytes())})).json()
    matched = {r["card_id"] for r in b["rows"] if r["status"] == "matched"}
    assert {"mtg:tst:1", "mtg:tst:2"} <= matched, b["rows"]


async def test_preview_resolve_confirm_and_skipped(mtg_cards, client):
    b = (await client.post("/api/v1/imports", files={"file": ("store.csv", (FIX / "store.csv").read_bytes())})).json()
    st = {r["line"]: r for r in b["rows"]}
    assert st[2]["status"] == "matched" and st[3]["status"] == "ambiguous" and len(st[3]["candidates"]) == 2
    assert st[4]["status"] == "matched" and st[5]["status"] == "error"
    b = (await client.patch(f"/api/v1/imports/{b['id']}/rows/3", json={"card_id": "mtg:oth:5"})).json()
    assert b["counts"]["matched"] == 3
    done = (await client.post(f"/api/v1/imports/{b['id']}/confirm")).json()
    assert done["status"] == "confirmed" and done["summary"]["units"] == 4
    skus = (await client.get("/api/v1/skus", params={"category": "single"})).json()["items"]
    bolt = next(s for s in skus if s["card_id"] == "mtg:tst:1")
    assert bolt["quantity"] == 2 and bolt["shelf_price_cents"] == 2500 and bolt["cost_cents"] == 1000
    hp = next(s for s in skus if s["card_id"] == "mtg:tst:2")
    assert hp["condition"] == "HP"
    detail = (await client.get(f"/api/v1/skus/{bolt['id']}")).json()
    assert detail["movements"][0]["reason"] == "import"
    csv = (await client.get(f"/api/v1/imports/{b['id']}/skipped.csv")).text
    assert "condición desconocida" in csv and "Shock" not in csv.split("\n", 2)[1]
    assert (await client.post(f"/api/v1/imports/{b['id']}/confirm")).status_code == 409


async def test_sealed_import_by_barcode(client):
    box = (await client.post("/api/v1/skus", json={"category_id": "sealed", "name": "Box", "shelf_price_cents": 189900,
                                                    "barcodes": ["7501000000001"]})).json()
    b = (await client.post("/api/v1/imports", files={"file": ("p.csv", (FIX / "store_sealed.csv").read_bytes())})).json()
    assert [r["status"] for r in b["rows"]] == ["matched", "unmatched"]
    await client.post(f"/api/v1/imports/{b['id']}/confirm")
    s = (await client.get(f"/api/v1/skus/{box['id']}")).json()
    assert s["quantity"] == 6 and s["cost_cents"] == 140000


async def test_count_scope_scan_differences_net_of_sales_and_close(client):
    await client.post("/api/v1/shifts", json={"opening_cash_cents": 0})
    mk = lambda name, q, cat="drink": client.post("/api/v1/skus", json={"category_id": cat, "name": name, "shelf_price_cents": 2500,  # noqa: E731
                                                                         "quantity": q, "barcodes": [f"75{q}{len(name)}"]})
    coke, water, chips, box = [(await mk(*a)).json() for a in (("Coca", 10), ("Agua", 5), ("Papas", 3, "snack"), ("Box", 2, "sealed"))]
    c = (await client.post("/api/v1/stock-counts", json={"name": "Refri", "category": "drink"})).json()
    assert {u["name"] for u in c["uncounted"]} == {"Coca", "Agua"}
    assert (await client.post(f"/api/v1/stock-counts/{c['id']}/lines", json={"sku_id": chips["id"], "counted": 1})).status_code == 409
    for _ in range(3):  # three scans
        await client.post(f"/api/v1/stock-counts/{c['id']}/lines", json={"code": coke["barcodes"][0]})
    await client.post(f"/api/v1/stock-counts/{c['id']}/lines", json={"sku_id": coke["id"], "counted": 8})
    # a Coca is sold after it was counted: not a false loss
    await client.post("/api/v1/sales", json={"lines": [{"sku_id": coke["id"]}], "payments": [{"method": "cash", "amount_cents": 2500}]})
    d = (await client.get(f"/api/v1/stock-counts/{c['id']}")).json()
    line = d["lines_detail"][0]
    assert (line["expected"], line["counted"], line["difference"], line["live"], line["moved_since"]) == (10, 8, -2, 9, -1)
    closed = (await client.post(f"/api/v1/stock-counts/{c['id']}/close", json={"zero_uncounted": True})).json()
    assert closed["status"] == "closed" and closed["summary"]["short"] == 2
    assert (await client.get(f"/api/v1/skus/{coke['id']}")).json()["quantity"] == 7   # 9 live − 2 missing
    assert (await client.get(f"/api/v1/skus/{water['id']}")).json()["quantity"] == 0  # uncounted, marked zero
    assert (await client.get(f"/api/v1/skus/{chips['id']}")).json()["quantity"] == 3  # other scope, untouched
    assert (await client.post(f"/api/v1/stock-counts/{c['id']}/lines", json={"sku_id": coke["id"], "counted": 1})).status_code == 409
    assert (await client.get("/api/v1/stock-counts")).json()[0]["summary"]["units_short"] == 7
