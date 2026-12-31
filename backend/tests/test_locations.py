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


async def test_planner_fills_low_stacks_opens_new_and_sends_binder_cards(synced, client, db):
    from app.services import skus as sku_svc
    from sqlalchemy import select as _s
    from app.models.card import Card
    cards = [{"id": i} for i in (await db.execute(_s(Card.id).where(Card.game_id == "riftbound").order_by(Card.id).limit(4))).scalars()]
    ids = []
    for i, c in enumerate(cards[:4]):
        s = await sku_svc.add_single_stock(db, c["id"], 60 if i < 3 else 1, shelf_price_cents=1000 if i < 3 else 200000)
        ids.append(s.id)
    await db.commit()
    for k, v in (("stack_capacity", 100), ("stack_refill_below", 50)):
        await client.patch(f"/api/v1/admin/settings/{k}", json={"value": v})
    d = (await client.post("/api/v1/locations", json={"kind": "drawer", "label": "Singles A"})).json()
    low = (await client.post("/api/v1/locations", json={"kind": "stack", "parent_id": d["id"]})).json()
    p = (await client.post("/api/v1/locations/plan", json={"drawer_id": d["id"]})).json()
    # 180 regular units: the empty existing stack takes 100, then a new D01-S02 takes 80; the $2,000 card wants a super binder
    assert [(s["code"], s["new"], s["from"], s["to"]) for s in p["stacks"]] == [("D01-S01", False, 1, 100), ("D01-S02", True, 101, 180)]
    assert p["binders"][0]["tier"] == "super" and p["binders"][0]["location_id"] is None and p["missing_binders"] == ["super:riftbound"]
    b = (await client.post("/api/v1/locations", json={"kind": "binder", "label": "Riftbound súper", "game_id": "riftbound", "tier": "super"})).json()
    r = (await client.post("/api/v1/locations/plan/apply", json={"drawer_id": d["id"]})).json()
    assert r["moved"] == 181
    tree = {l["code"]: l for l in (await client.get("/api/v1/locations")).json()["locations"]}
    assert (tree["SIN"]["units"], tree["D01-S01"]["units"], tree["D01-S02"]["units"], tree[b["code"]]["units"]) == (0, 100, 80, 1)
    assert tree["D01-S01"]["state"] == "full" and low["code"] == "D01-S01"
    assert (await client.get("/api/v1/locations/health/invariant")).json()["ok"]
    assert (await client.post("/api/v1/locations/plan", json={"drawer_id": low["id"]})).status_code == 422


async def test_planner_binder_tier_uses_market_price(synced, client, db, monkeypatch):
    from sqlalchemy import select as _s
    from app.models.card import Card
    from app.services import skus as sku_svc
    cid = (await db.execute(_s(Card.id).where(Card.game_id == "riftbound").limit(1))).scalar()
    await sku_svc.add_single_stock(db, cid, 2, shelf_price_cents=1000)   # cheap on the shelf…
    await db.commit()

    async def fake(db_, sku, **kw):
        return {"available": True, "base_mxn_cents": 40000}            # …but $400 on the market
    monkeypatch.setattr(sku_svc, "price_suggestion", fake)
    d = (await client.post("/api/v1/locations", json={"kind": "drawer"})).json()
    p = (await client.post("/api/v1/locations/plan", json={"drawer_id": d["id"]})).json()
    assert p["binders"][0]["tier"] == "special" and p["binders"][0]["market_cents"] == 40000 and p["stacks"] == []


async def test_audit_and_disband(synced, client, db):
    from sqlalchemy import select as _s
    from app.models.card import Card
    from app.services import skus as sku_svc
    ids = list((await db.execute(_s(Card.id).where(Card.game_id == "riftbound").limit(3))).scalars())
    a = await sku_svc.add_single_stock(db, ids[0], 3, shelf_price_cents=100)
    b = await sku_svc.add_single_stock(db, ids[1], 2, shelf_price_cents=100)
    c = await sku_svc.add_single_stock(db, ids[2], 1, shelf_price_cents=100)
    await db.commit()
    d = (await client.post("/api/v1/locations", json={"kind": "drawer"})).json()
    st = (await client.post("/api/v1/locations", json={"kind": "stack", "parent_id": d["id"]})).json()
    await client.post("/api/v1/locations/plan/apply", json={"drawer_id": d["id"]})
    # the stack has a×3, b×2, c×1; the count finds a×2, b×3, c×1 and an unknown code
    codes = [a.code, a.code, b.code, b.code, b.code.lower(), c.code, "NOEXISTE"]
    p = (await client.post(f"/api/v1/locations/{st['id']}/audit", json={"codes": codes})).json()
    diffs = {r["sku_id"]: r["diff"] for r in p["rows"]}
    assert diffs == {a.id: -1, b.id: 1, c.id: 0} and p["unknown"] == ["NOEXISTE"] and p["differences"] == 2
    r = (await client.post(f"/api/v1/locations/{st['id']}/audit", json={"codes": codes, "accept": [a.id]})).json()
    assert r["changed"] == 1
    assert (await client.get(f"/api/v1/skus/{a.id}")).json()["quantity"] == 2          # lost one, accepted
    assert (await client.get(f"/api/v1/skus/{b.id}")).json()["quantity"] == 2          # found one, not accepted
    assert (await client.get("/api/v1/locations/health/invariant")).json()["ok"]
    assert (await client.post(f"/api/v1/locations/{st['id']}/disband")).json()["moved"] == 5
    tree = {l["code"]: l["units"] for l in (await client.get("/api/v1/locations")).json()["locations"]}
    assert tree["SIN"] == 5 and tree[st["code"]] == 0
    assert (await client.post(f"/api/v1/locations/{d['id']}/disband")).status_code == 409


async def test_search_shows_locations_and_sale_takes_from_chosen_stack(synced, client, db):
    from sqlalchemy import select as _s
    from app.models.card import Card
    from app.services import skus as sku_svc
    cid = (await db.execute(_s(Card.id).where(Card.game_id == "riftbound").limit(1))).scalar()
    s = await sku_svc.add_single_stock(db, cid, 4, shelf_price_cents=1000)
    await db.commit()
    d = (await client.post("/api/v1/locations", json={"kind": "drawer"})).json()
    a = (await client.post("/api/v1/locations", json={"kind": "stack", "parent_id": d["id"]})).json()
    b = (await client.post("/api/v1/locations", json={"kind": "stack", "parent_id": d["id"]})).json()
    hold = next(l for l in (await client.get("/api/v1/locations")).json()["locations"] if l["code"] == "SIN")
    for st, n in ((a, 3), (b, 1)):
        await client.post("/api/v1/locations/move", json={"sku_id": s.id, "from_id": hold["id"], "to_id": st["id"], "qty": n})
    found = (await client.get(f"/api/v1/skus/{s.id}")).json()
    assert {x["code"]: x["qty"] for x in found["locations"]} == {a["code"]: 3, b["code"]: 1}
    r = await client.post("/api/v1/sales", json={"lines": [{"sku_id": s.id, "location_id": b["id"]}], "expected_total_cents": 1000,
                                                 "payments": [{"method": "card", "amount_cents": 1000, "reference": "x"}]})
    assert r.status_code == 201, r.text
    assert {x["code"]: x["qty"] for x in (await client.get(f"/api/v1/skus/{s.id}")).json()["locations"]} == {a["code"]: 3}


async def test_binder_report(synced, client, db, monkeypatch):
    from sqlalchemy import select as _s
    from app.models.card import Card
    from app.services import skus as sku_svc
    ids = list((await db.execute(_s(Card.id).where(Card.game_id == "riftbound").limit(3))).scalars())
    a = await sku_svc.add_single_stock(db, ids[0], 1, shelf_price_cents=100)
    b = await sku_svc.add_single_stock(db, ids[1], 1, shelf_price_cents=100)
    c = await sku_svc.add_single_stock(db, ids[2], 2, shelf_price_cents=100)
    await db.commit()
    price = {a.id: 40000, b.id: 1000, c.id: 200000}

    async def fake(db_, sku, **kw):
        return {"available": True, "base_mxn_cents": price[sku.id]}
    monkeypatch.setattr(sku_svc, "price_suggestion", fake)
    d = (await client.post("/api/v1/locations", json={"kind": "drawer"})).json()
    sp = (await client.post("/api/v1/locations", json={"kind": "binder", "game_id": "riftbound", "tier": "special"})).json()
    su = (await client.post("/api/v1/locations", json={"kind": "binder", "game_id": "riftbound", "tier": "super"})).json()
    await client.post("/api/v1/locations/plan/apply", json={"drawer_id": d["id"]})   # a→special, c→super, b→stack
    price.update({a.id: 1000, b.id: 35000, c.id: 50000})                             # the week's price changes
    r = (await client.get("/api/v1/locations/binder-report")).json()
    assert [(i["sku_id"], i["to_code"]) for i in r["to_binder"]] == [(b.id, sp["code"])]
    assert [i["sku_id"] for i in r["to_stacks"]] == [a.id]
    assert [(i["sku_id"], i["qty"], i["to_code"]) for i in r["downgrade"]] == [(c.id, 2, sp["code"])] and r["upgrade"] == []
    assert su["code"] and (await client.get("/api/v1/dashboard")).json()["binders"]["downgrade"] == 2


async def test_auto_plan_preview_then_apply_creates_drawer_and_binder(synced, client, db):
    """«Acomodar todo»: preview saves nothing; apply creates the game's drawer, stacks and missing binder."""
    from app.services import skus as sku_svc
    from sqlalchemy import select as _s
    from app.models.card import Card
    from app.models.location import Location
    ids = (await db.execute(_s(Card.id).where(Card.game_id == "riftbound").order_by(Card.id).limit(3))).scalars().all()
    await sku_svc.add_single_stock(db, ids[0], 30, shelf_price_cents=1000)
    await sku_svc.add_single_stock(db, ids[1], 10, shelf_price_cents=1000)
    await sku_svc.add_single_stock(db, ids[2], 1, shelf_price_cents=500000)          # binder price
    await db.commit()
    before = (await client.get("/api/v1/locations")).json()["locations"]
    p = (await client.post("/api/v1/locations/auto-plan")).json()
    assert p["moved"] == 41 and p["left"] == 0 and len(p["new_drawers"]) == 1 and p["new_drawers"][0]["game_id"] == "riftbound"
    assert [b["tier"] for b in p["new_binders"]] == ["super"] and p["groups"][0]["units_to_stacks"] == 40
    assert (await client.get("/api/v1/locations")).json()["locations"] == before          # preview rolled back
    a = (await client.post("/api/v1/locations/auto-plan/apply")).json()
    assert a["moved"] == 41 and a["left"] == 0
    kinds = {l.kind for l in (await db.execute(_s(Location))).scalars()}
    assert {"drawer", "stack", "binder"} <= kinds
    assert (await client.post("/api/v1/locations/auto-plan")).json()["moved"] == 0      # nothing left to sort
