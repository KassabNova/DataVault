"""E3 task 6: prizes (fixed and share of the fees) and attendance points."""


async def _customer(client, name, phone):
    r = await client.post("/api/v1/customers", json={"name": name, "email": f"{phone}@x.mx"})
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


async def _bal(client, cid):
    return (await client.get(f"/api/v1/customers/{cid}")).json()


async def test_prizes_and_attendance(client):
    t = (await client.post("/api/v1/tournaments", json={"name": "Riftbound", "game_id": "riftbound", "entry_fee_cents": 10000})).json()
    tid = t["id"]
    ana, beto = await _customer(client, "Ana", "3311111111"), await _customer(client, "Beto", "3322222222")
    pa = (await client.post(f"/api/v1/tournaments/{tid}/players", json={"name": "Ana", "customer_id": ana})).json()["id"]
    pb = (await client.post(f"/api/v1/tournaments/{tid}/players", json={"name": "Beto", "customer_id": beto})).json()["id"]
    pc = (await client.post(f"/api/v1/tournaments/{tid}/players", json={"name": "Carla"})).json()["id"]
    pd = (await client.post(f"/api/v1/tournaments/{tid}/players", json={"name": "Dani"})).json()["id"]
    # all four pay: pool $400
    sku = (await client.get(f"/api/v1/tournaments/{tid}/fees")).json()["entry_sku_id"]
    r = await client.post("/api/v1/sales", json={"lines": [{"sku_id": sku, "tournament_player_id": p} for p in (pa, pb, pc, pd)],
                                                 "expected_total_cents": 40000, "payments": [{"method": "card", "amount_cents": 40000, "reference": "x"}]})
    assert r.status_code == 201, r.text
    # 1st: 35 % of fees + booster; 2nd: 20 %; 3rd: $50 fixed; overlapping or >100 % plans are refused
    bad = await client.put(f"/api/v1/tournaments/{tid}/prizes/rules", json={"rules": [{"place_from": 1, "place_to": 2, "credit_cents": 100}, {"place_from": 2, "credit_cents": 1}]})
    assert bad.status_code == 422
    rules = [{"place_from": 1, "basis": "pct_of_fees", "pct_bp": 3500, "product_text": "Sobre"},
             {"place_from": 2, "basis": "pct_of_fees", "pct_bp": 2000},
             {"place_from": 3, "credit_cents": 5000}]
    p = (await client.put(f"/api/v1/tournaments/{tid}/prizes/rules", json={"rules": rules})).json()
    assert p["pool_cents"] == 40000 and [x["credit_cents"] for x in p["preview"]] == [14000, 8000, 5000]
    assert (await client.post(f"/api/v1/tournaments/{tid}/prizes/pay", json={})).status_code == 409    # not finished
    # play one round: Ana and Beto win; Carla gets nothing so she isn't 3rd necessarily
    r1 = (await client.post(f"/api/v1/tournaments/{tid}/start")).json()
    for m in r1["pairings"]:
        await client.post(f"/api/v1/tournaments/{tid}/results", json={"p1_id": m["p1_id"], "p2_id": m["p2_id"], "p1_wins": 2, "p2_wins": 0})
    done = (await client.post(f"/api/v1/tournaments/{tid}/complete")).json()
    assert done["attendance_awarded"] == 2
    assert (await client.post(f"/api/v1/tournaments/{tid}/complete")).json()["attendance_awarded"] == 0   # once per player
    p = (await client.get(f"/api/v1/tournaments/{tid}/prizes")).json()
    guests = [x for x in p["preview"] if x["needs_customer"]]
    assert guests, p["preview"]
    assert (await client.post(f"/api/v1/tournaments/{tid}/prizes/pay", json={})).status_code == 409    # guest blocks
    # link one guest to a new customer (gets attendance now), skip the other
    carla = await _customer(client, "Carla", "3333333333")
    g0 = guests[0]
    assert (await client.post(f"/api/v1/tournaments/{tid}/players/{g0['player_id']}/link", json={"customer_id": carla})).status_code == 200
    assert (await client.post(f"/api/v1/tournaments/{tid}/players/{g0['player_id']}/link", json={"customer_id": ana})).status_code == 409
    skip = [x["player_id"] for x in guests[1:]]
    before = {cid: (await _bal(client, cid))["credit_cents"] for cid in (ana, beto, carla)}
    pay = (await client.post(f"/api/v1/tournaments/{tid}/prizes/pay", json={"skip_player_ids": skip})).json()
    p = (await client.get(f"/api/v1/tournaments/{tid}/prizes")).json()
    credited = sum(x["credit_cents"] for x in p["paid"] if x["credited"])
    assert pay["credited_cents"] == credited and p["paid_at"] and len(p["paid"]) == 3
    after = {cid: (await _bal(client, cid))["credit_cents"] for cid in (ana, beto, carla)}
    assert sum(after.values()) - sum(before.values()) == credited
    assert (await client.post(f"/api/v1/tournaments/{tid}/prizes/pay", json={})).status_code == 409    # once
    assert (await client.put(f"/api/v1/tournaments/{tid}/prizes/rules", json={"rules": rules})).status_code == 422
    assert (await _bal(client, carla))["points_cents"] == 1000    # attendance after linking
