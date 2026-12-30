"""E3 tasks 3–4: registration (online, waiting list, check-in), editing, round tools, timer, CSV, top cut."""
from datetime import datetime, timedelta

PW = "una-clave-segura"


async def _customer(client, name, email):
    r = await client.post("/api/v1/public/auth/register", headers={"Authorization": ""},
                          json={"name": name, "email": email, "password": PW, "accept_terms": True})
    return {"Authorization": f"Bearer {r.json()['token']}"}


async def _tournament(client, **kw):
    t = (await client.post("/api/v1/tournaments", json={"name": "Riftbound viernes", "game_id": "riftbound", **kw})).json()
    return t


async def test_online_signup_waitlist_checkin_and_cancel(client, anon, outbox):
    ev = (await client.post("/api/v1/events", json={"title": "Torneo RB", "game_id": "riftbound", "signup_mode": "tournament",
                                                     "capacity": 2, "starts_at": (datetime.utcnow() + timedelta(days=2)).isoformat()})).json()
    ana, beto, caro = [await _customer(client, n, f"{n.lower()}@x.mx") for n in ("Ana", "Beto", "Caro")]
    assert (await anon.get(f"/api/v1/public/events/{ev['id']}")).json()["signup_open"] is True
    assert (await anon.post(f"/api/v1/public/events/{ev['id']}/signup", headers=ana)).json()["status"] == "signed_up"
    assert (await anon.post(f"/api/v1/public/events/{ev['id']}/signup", headers=ana)).status_code == 409
    await anon.post(f"/api/v1/public/events/{ev['id']}/signup", headers=beto)
    r = (await anon.post(f"/api/v1/public/events/{ev['id']}/signup", headers=caro)).json()
    assert r["status"] == "waitlist" and outbox.messages()[-1]["To"] == "caro@x.mx"
    assert (await anon.get(f"/api/v1/public/events/{ev['id']}", headers=caro)).json()["my_signup"] == "waitlist"
    t = (await client.post(f"/api/v1/tournaments/for-event/{ev['id']}")).json()
    players = {p["name"]: p for p in (await client.get(f"/api/v1/tournaments/{t['id']}")).json()["players"]}
    assert {n: p["status"] for n, p in players.items()} == {"Ana": "registered", "Beto": "registered", "Caro": "waitlist"}
    assert (await client.post(f"/api/v1/tournaments/{t['id']}/players/{players['Caro']['id']}/check-in")).status_code == 409
    await anon.delete(f"/api/v1/public/events/{ev['id']}/signup", headers=beto)          # Caro moves up
    players = {p["name"]: p for p in (await client.get(f"/api/v1/tournaments/{t['id']}")).json()["players"]}
    assert players["Caro"]["status"] == "registered" and players["Beto"]["status"] == "cancelled"
    for n in ("Ana", "Caro"):
        assert (await client.post(f"/api/v1/tournaments/{t['id']}/players/{players[n]['id']}/check-in")).json()["status"] == "checked_in"
    # a walk-in at the counter when full goes to the waiting list; raising the cap seats them
    w = (await client.post(f"/api/v1/tournaments/{t['id']}/players", json={"name": "Diego"})).json()
    assert w["status"] == "waitlist"
    await client.patch(f"/api/v1/tournaments/{t['id']}", json={"max_players": 3})
    players = {p["name"]: p for p in (await client.get(f"/api/v1/tournaments/{t['id']}")).json()["players"]}
    assert players["Diego"]["status"] == "registered"
    start = (await client.post(f"/api/v1/tournaments/{t['id']}/start")).json()   # Diego isn't checked in: not paired
    ids = {x["p1_id"] for x in start["pairings"]} | {x["p2_id"] for x in start["pairings"] if x["p2_id"]}
    assert ids == {players["Ana"]["id"], players["Caro"]["id"]}
    assert (await anon.get(f"/api/v1/public/events/{ev['id']}")).json()["signup_open"] is False
    assert (await client.patch(f"/api/v1/tournaments/{t['id']}", json={"max_players": 8})).status_code == 409


async def test_swap_undo_timer_csv(client):
    t = await _tournament(client, round_minutes=50)
    ids = [(await client.post(f"/api/v1/tournaments/{t['id']}/players", json={"name": f"P{i}"})).json()["id"] for i in range(5)]
    r1 = (await client.post(f"/api/v1/tournaments/{t['id']}/start")).json()
    a, b = r1["pairings"][0], r1["pairings"][1]
    s = await client.post(f"/api/v1/tournaments/{t['id']}/rounds/current/swap", json={"player_a": a["p2_id"], "player_b": b["p1_id"]})
    assert s.status_code == 200
    now = {frozenset((x["p1_id"], x["p2_id"])) for x in (await client.get(f"/api/v1/tournaments/{t['id']}")).json()["rounds"][0]["pairings"]}
    assert frozenset((a["p1_id"], b["p1_id"])) in now and frozenset((a["p2_id"], b["p2_id"])) in now
    # swapping with the bye player puts the bye on the other one
    bye = next(x for x in r1["pairings"] if x["p2_id"] is None)["p1_id"]
    assert (await client.post(f"/api/v1/tournaments/{t['id']}/rounds/current/swap", json={"player_a": bye, "player_b": a["p1_id"]})).status_code == 200
    rnd = (await client.get(f"/api/v1/tournaments/{t['id']}")).json()["rounds"][0]["pairings"]
    assert next(x for x in rnd if x["p2_id"] is None)["p1_id"] == a["p1_id"]
    # timer: pause, add, resume
    tm = (await client.post(f"/api/v1/tournaments/{t['id']}/timer", json={"action": "pause"})).json()
    assert tm["state"] == "paused" and 2990 <= tm["remaining_seconds"] <= 3000
    tm = (await client.post(f"/api/v1/tournaments/{t['id']}/timer", json={"action": "add", "minutes": 5})).json()
    assert tm["remaining_seconds"] >= 3290
    assert (await client.post(f"/api/v1/tournaments/{t['id']}/timer", json={"action": "resume"})).json()["state"] == "running"
    # undo pairing goes back to registration; pairing again works
    u = (await client.post(f"/api/v1/tournaments/{t['id']}/rounds/current/undo")).json()
    assert u["status"] == "registration"
    r1 = (await client.post(f"/api/v1/tournaments/{t['id']}/start")).json()
    x = r1["pairings"][0]
    await client.post(f"/api/v1/tournaments/{t['id']}/results", json={"p1_id": x["p1_id"], "p2_id": x["p2_id"], "p1_wins": 2})
    assert (await client.post(f"/api/v1/tournaments/{t['id']}/rounds/current/undo")).status_code == 409
    csv = await client.get(f"/api/v1/tournaments/{t['id']}/standings.csv")
    assert csv.status_code == 200 and "lugar,jugador,puntos" in csv.text and len(csv.text.strip().splitlines()) == 6
    assert len(ids) == 5


async def test_swiss_with_top_cut_final_places(client):
    t = await _tournament(client, kind="swiss_top_cut", swiss_rounds=2)
    await client.patch(f"/api/v1/tournaments/{t['id']}", json={"top_cut_size": 4})
    assert (await client.patch(f"/api/v1/tournaments/{t['id']}", json={"top_cut_size": 3})).status_code == 422
    for i in range(6):
        await client.post(f"/api/v1/tournaments/{t['id']}/players", json={"name": f"P{i}"})

    async def play_round(rnd):
        for x in rnd["pairings"]:
            if x["p2_id"]:
                await client.post(f"/api/v1/tournaments/{t['id']}/results", json={"p1_id": x["p1_id"], "p2_id": x["p2_id"], "p1_wins": 2})

    rnd = (await client.post(f"/api/v1/tournaments/{t['id']}/start")).json()
    await play_round(rnd)
    rnd = (await client.post(f"/api/v1/tournaments/{t['id']}/next-round")).json()
    await play_round(rnd)
    top = (await client.post(f"/api/v1/tournaments/{t['id']}/next-round")).json()
    assert top["stage"] == "top" and len(top["pairings"]) == 2
    x = top["pairings"][0]
    assert (await client.post(f"/api/v1/tournaments/{t['id']}/results", json={"p1_id": x["p1_id"], "p2_id": x["p2_id"], "draw": True})).status_code == 422
    await play_round(top)
    assert (await client.post(f"/api/v1/tournaments/{t['id']}/complete")).status_code == 400   # final not played
    final = (await client.post(f"/api/v1/tournaments/{t['id']}/next-round")).json()
    assert len(final["pairings"]) == 1
    champ = final["pairings"][0]["p2_id"]
    await client.post(f"/api/v1/tournaments/{t['id']}/results", json={"p1_id": final["pairings"][0]["p1_id"], "p2_id": champ, "p2_wins": 2})
    done = (await client.post(f"/api/v1/tournaments/{t['id']}/complete")).json()
    players = {p["id"]: p for p in (await client.get(f"/api/v1/tournaments/{t['id']}")).json()["players"]}
    assert players[champ]["final_place"] == 1 and done["standings"][0]["rank"] == 1
    assert sorted(p["final_place"] for p in players.values()) == [1, 2, 3, 4, 5, 6]


async def test_single_elimination(client):
    t = await _tournament(client, kind="single_elimination")
    for i in range(3):
        await client.post(f"/api/v1/tournaments/{t['id']}/players", json={"name": f"P{i}"})
    r1 = (await client.post(f"/api/v1/tournaments/{t['id']}/start")).json()
    assert r1["stage"] == "top" and len(r1["pairings"]) == 2 and sum(1 for x in r1["pairings"] if x["p2_id"] is None) == 1
