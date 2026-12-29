"""E3 task 2: tournaments on the new tables, with an event, through the existing staff API."""


async def test_full_swiss_event_flow(client, db):
    t = (await client.post("/api/v1/tournaments", json={"name": "Riftbound viernes", "game_id": "riftbound", "entry_fee_cents": 10000})).json()
    assert t["event_id"] and len(t["public_code"]) == 6
    ids = [(await client.post(f"/api/v1/tournaments/{t['id']}/players", json={"name": n})).json()["id"] for n in "ABCDE"]
    r1 = (await client.post(f"/api/v1/tournaments/{t['id']}/start")).json()
    assert r1["round"] == 1 and sum(1 for p in r1["pairings"] if p["p2_id"]) == 2 and any(p["p2_id"] is None for p in r1["pairings"])
    assert (await client.post(f"/api/v1/tournaments/{t['id']}/next-round")).status_code == 400  # results pending
    for p in r1["pairings"]:
        if p["p2_id"]:
            r = await client.post(f"/api/v1/tournaments/{t['id']}/results", json={"p1_id": p["p1_id"], "p2_id": p["p2_id"], "p1_wins": 2, "p2_wins": 1})
            assert r.status_code == 200
    first = r1["pairings"][0]
    assert (await client.post(f"/api/v1/tournaments/{t['id']}/results/undo", json={"p1_id": first["p1_id"], "p2_id": first["p2_id"]})).status_code == 200
    await client.post(f"/api/v1/tournaments/{t['id']}/results", json={"p1_id": first["p2_id"], "p2_id": first["p1_id"], "p1_wins": 0, "p2_wins": 2})
    r2 = (await client.post(f"/api/v1/tournaments/{t['id']}/next-round")).json()
    assert r2["round"] == 2 and r2["rematches"] == 0
    bye1 = next(p["p1_id"] for p in r1["pairings"] if p["p2_id"] is None)
    assert next(p["p1_id"] for p in r2["pairings"] if p["p2_id"] is None) != bye1
    d = (await client.get(f"/api/v1/tournaments/{t['id']}")).json()
    assert d["current_round"] == 2 and len(d["rounds"]) == 2 and d["suggested_rounds"] == 3
    assert sum(p["points"] for p in d["players"]) == 12  # round 1: two wins + bye; round 2: its bye is already scored
    await client.delete(f"/api/v1/tournaments/{t['id']}/players/{ids[0]}")
    done = (await client.post(f"/api/v1/tournaments/{t['id']}/complete")).json()
    assert done["status"] == "completed" and [s["rank"] for s in done["standings"]] == [1, 2, 3, 4, 5]
    ev = (await client.get("/api/v1/public/shop/home")).json()
    assert ev is not None


async def test_seeded_spaces_and_example_series(db):
    from sqlalchemy import text
    spaces = (await db.execute(text("SELECT name, capacity, parent_id FROM event_space ORDER BY sort"))).all()
    assert [(n, c) for n, c, _ in spaces] == [("Zona de juego completa", 24), ("Zona de juego A", 8), ("Zona de juego B", 16)]
    assert (await db.execute(text("SELECT COUNT(*) FROM event_series"))).scalar() == 2
