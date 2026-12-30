"""E5 task 8: locations and the invariant sum(location_stock) == quantity for singles."""
import random

import pytest

from tests.test_tcgcsv import riftbound, run_sync, snapshot  # noqa: F401

from app.services import inventory, locations


@pytest.fixture
async def synced(riftbound, snapshot, tmp_path):  # noqa: F811
    await run_sync(snapshot, tmp_path)


async def _single(client, synced_card="riftbound:ogn:001/298", finish="normal"):
    r = await client.post("/api/v1/skus", json={"source": "card", "card_id": synced_card, "finish": finish, "shelf_price_cents": 1000})
    return r.json()


async def test_drawers_stacks_move_and_where(synced, client, db):
    s = await _single(client)
    await client.post(f"/api/v1/skus/{s['id']}/receive", json={"quantity": 5})
    t = (await client.get("/api/v1/locations")).json()
    hold = next(l for l in t["locations"] if l["code"] == "SIN")
    assert hold["units"] == 5 and t["stack_capacity"] == 100
    d = (await client.post("/api/v1/locations", json={"kind": "drawer", "label": "Riftbound A", "game_id": "riftbound"})).json()
    st = (await client.post("/api/v1/locations", json={"kind": "stack", "parent_id": d["id"]})).json()
    st2 = (await client.post("/api/v1/locations", json={"kind": "stack", "parent_id": d["id"]})).json()
    assert (d["code"], st["code"], st2["code"], st["game_id"]) == ("D01", "D01-S01", "D01-S02", "riftbound")
    assert (await client.post("/api/v1/locations", json={"kind": "stack"})).status_code == 422
    w = (await client.post("/api/v1/locations/move", json={"sku_id": s["id"], "from_id": hold["id"], "to_id": st["id"], "qty": 3})).json()
    assert {x["code"]: x["qty"] for x in w} == {"SIN": 2, "D01-S01": 3}
    assert (await client.post("/api/v1/locations/move", json={"sku_id": s["id"], "from_id": hold["id"], "to_id": d["id"], "qty": 1})).status_code == 409
    assert (await client.post("/api/v1/locations/move", json={"sku_id": s["id"], "from_id": st2["id"], "to_id": st["id"], "qty": 1})).status_code == 409
    # selling takes from "Sin ubicar" first, then the fullest stack
    await inventory.sell(db, s["id"], 3)
    await db.commit()
    assert {x["code"]: x["qty"] for x in (await client.get(f"/api/v1/locations/sku/{s['id']}")).json()} == {"D01-S01": 2}
    assert (await client.patch(f"/api/v1/locations/{st['id']}", json={"active": False})).status_code == 409
    assert (await client.get("/api/v1/locations/health/invariant")).json()["ok"]
    assert (await client.get(f"/api/v1/locations/{st['id']}/contents")).json()[0]["qty"] == 2


async def test_invariant_holds_under_random_operations(synced, client, db):
    a = await _single(client)
    b = await _single(client, finish="foil")
    other = (await client.post("/api/v1/skus", json={"category_id": "sealed", "name": "Caja", "shelf_price_cents": 1, "quantity": 3})).json()
    d = (await client.post("/api/v1/locations", json={"kind": "drawer"})).json()
    stacks = [(await client.post("/api/v1/locations", json={"kind": "stack", "parent_id": d["id"]})).json()["id"] for _ in range(3)]
    hold = (await locations.holding(db)).id
    rnd = random.Random(7)
    for _ in range(200):
        sku = rnd.choice([a["id"], b["id"]])
        op = rnd.choice(["receive", "sell", "reserve", "release", "move", "count"])
        try:
            if op == "receive":
                await inventory.apply(db, sku, rnd.randint(1, 4), "receive", location_id=rnd.choice([None, *stacks]))
            elif op == "sell":
                await inventory.sell(db, sku, rnd.randint(1, 3))
            elif op == "reserve":
                await inventory.reserve(db, sku, 1)
            elif op == "release":
                await inventory.release(db, sku, 1)
            elif op == "move":
                w = (await locations.where(db, [sku])).get(sku, [])
                if w:
                    src = rnd.choice(w)
                    await locations.move(db, sku, src["location_id"], rnd.choice([hold, *stacks]), rnd.randint(1, src["qty"]))
            else:
                await inventory.set_counted(db, sku, rnd.randint(0, 6))
            await db.commit()
        except (inventory.InventoryError, locations.LocationError):
            await db.rollback()
        assert await locations.mismatches(db) == []
    assert other["quantity"] == 3   # sealed products are not located
