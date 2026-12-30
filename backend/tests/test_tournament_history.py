"""E3 task 9: a customer's tournaments (staff profile and Mi cuenta)."""
from tests.test_customer_accounts import _register


async def test_player_history(client):
    token = await _register(client, "Ana Historia", "ana.h@x.mx")
    me = {"Authorization": f"Bearer {token}"}
    cid = (await client.get("/api/v1/public/auth/me", headers=me)).json()["id"]
    t = (await client.post("/api/v1/tournaments", json={"name": "Riftbound viernes", "game_id": "riftbound"})).json()
    pa = (await client.post(f"/api/v1/tournaments/{t['id']}/players", json={"name": "Ana Historia", "customer_id": cid, "check_in": True})).json()["id"]
    pb = (await client.post(f"/api/v1/tournaments/{t['id']}/players", json={"name": "Beto", "check_in": True})).json()["id"]
    await client.put(f"/api/v1/tournaments/{t['id']}/prizes/rules", json={"rules": [{"place_from": 1, "credit_cents": 20000, "product_text": "Sobre"}]})
    r1 = (await client.post(f"/api/v1/tournaments/{t['id']}/start")).json()
    m = r1["pairings"][0]
    winner_first = m["p1_id"] == pa
    await client.post(f"/api/v1/tournaments/{t['id']}/results", json={"p1_id": m["p1_id"], "p2_id": m["p2_id"],
                                                                      "p1_wins": 2 if winner_first else 0, "p2_wins": 0 if winner_first else 2})
    await client.post(f"/api/v1/tournaments/{t['id']}/complete")
    assert (await client.post(f"/api/v1/tournaments/{t['id']}/prizes/pay", json={})).status_code == 200
    # a cancelled tournament doesn't show
    t2 = (await client.post("/api/v1/tournaments", json={"name": "Cancelado", "game_id": "riftbound"})).json()
    await client.post(f"/api/v1/tournaments/{t2['id']}/players", json={"name": "Ana Historia", "customer_id": cid})
    await client.post(f"/api/v1/tournaments/{t2['id']}/cancel")
    staff = (await client.get(f"/api/v1/customers/{cid}/tournaments")).json()
    mine = (await client.get("/api/v1/public/me/tournaments", headers=me)).json()
    assert staff == mine and len(mine) == 1
    h = mine[0]
    assert h["final_place"] == 1 and h["record"]["wins"] == 1 and h["record"]["losses"] == 0 and h["players"] == 2
    assert h["prize"] == {"credit_cents": 20000, "product_text": "Sobre"} and pb
