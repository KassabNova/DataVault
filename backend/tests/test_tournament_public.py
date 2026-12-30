"""E3 task 8: public player page / store screen data, and email on waiting-list promotion."""


async def test_public_page_and_waitlist_email(client, outbox):
    t = (await client.post("/api/v1/tournaments", json={"name": "Lorcana sábado", "game_id": "lorcana", "max_players": 2})).json()
    tid, code = t["id"], t["public_code"]
    r = await client.post("/api/v1/customers", json={"name": "Wendy Espera", "email": "wendy@x.mx"})
    wendy = r.json()["id"]
    a = (await client.post(f"/api/v1/tournaments/{tid}/players", json={"name": "Ana García"})).json()["id"]
    await client.post(f"/api/v1/tournaments/{tid}/players", json={"name": "Beto"})
    w = (await client.post(f"/api/v1/tournaments/{tid}/players", json={"name": "Wendy Espera", "customer_id": wendy})).json()
    assert w["status"] == "waitlist"
    before = len(outbox.messages())
    await client.delete(f"/api/v1/tournaments/{tid}/players/{a}")            # Ana cancels before round 1 → Wendy promoted
    msgs = outbox.messages()[before:]
    assert any(m["To"] == "wendy@x.mx" for m in msgs)
    pub = await client.get(f"/api/v1/public/tournaments/{code.lower()}")
    assert pub.status_code == 200 and pub.json()["status"] == "registration" and pub.json()["pairings"] == []
    await client.post(f"/api/v1/tournaments/{tid}/players/{w['id']}/check-in")
    for p in (await client.get(f"/api/v1/tournaments/{tid}")).json()["players"]:
        if p["status"] == "registered":
            await client.post(f"/api/v1/tournaments/{tid}/players/{p['id']}/check-in")
    await client.post(f"/api/v1/tournaments/{tid}/start")
    d = (await client.get(f"/api/v1/public/tournaments/{code}")).json()
    assert d["round"] == 1 and d["timer"]["state"] in ("idle", "running") and len(d["pairings"]) == 1
    names = {d["pairings"][0]["p1"], d["pairings"][0]["p2"]}
    assert names == {"Beto", "Wendy E."}          # short public names
    assert not d["round_complete"]
    assert (await client.get("/api/v1/public/tournaments/ZZZZZZ")).status_code == 404
