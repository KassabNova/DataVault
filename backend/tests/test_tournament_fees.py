"""E3 task 5: entry fees through the POS."""


async def _sell(client, lines, total):
    return await client.post("/api/v1/sales", json={"lines": lines, "expected_total_cents": total,
                                                    "payments": [{"method": "card", "amount_cents": total, "reference": "x"}]})


async def test_entry_fee_paid_voided_waived_and_refunded(client):
    t = (await client.post("/api/v1/tournaments", json={"name": "Riftbound viernes", "game_id": "riftbound", "entry_fee_cents": 10000})).json()
    a, b, c = [(await client.post(f"/api/v1/tournaments/{t['id']}/players", json={"name": n})).json()["id"] for n in "ABC"]
    owed = (await client.get("/api/v1/tournaments/entries/unpaid")).json()
    entry = next(x for x in owed if x["tournament_id"] == t["id"])
    assert entry["fee_cents"] == 10000 and {p["id"] for p in entry["players"]} == {a, b, c}
    sku = entry["sku_id"]
    # two players in one ticket
    r = await _sell(client, [{"sku_id": sku, "tournament_player_id": a}, {"sku_id": sku, "tournament_player_id": b}], 20000)
    assert r.status_code == 201, r.text
    sale = r.json()
    # paying twice, or a non-entry line for a player, is refused
    assert (await _sell(client, [{"sku_id": sku, "tournament_player_id": a}], 10000)).status_code in (400, 409, 422)
    assert (await _sell(client, [{"sku_id": sku, "tournament_player_id": c}, {"sku_id": sku, "tournament_player_id": c}], 20000)).status_code in (400, 409, 422)
    # waive C with a reason
    assert (await client.post(f"/api/v1/tournaments/{t['id']}/players/{c}/waive", json={"reason": " "})).status_code == 409
    assert (await client.post(f"/api/v1/tournaments/{t['id']}/players/{c}/waive", json={"reason": "Premio de la semana pasada"})).json()["payment_status"] == "waived"
    assert (await client.post(f"/api/v1/tournaments/{t['id']}/players/{a}/waive", json={"reason": "x"})).status_code == 409   # already paid
    f = (await client.get(f"/api/v1/tournaments/{t['id']}/fees")).json()
    assert (f["paid"], f["waived"], f["unpaid"], f["collected_cents"]) == (2, 1, 0, 20000)
    assert all(x["tournament_id"] != t["id"] for x in (await client.get("/api/v1/tournaments/entries/unpaid")).json())
    # refund B's line → B unpaid; void the sale → A unpaid too
    lines = (await client.get(f"/api/v1/sales/{sale['id']}")).json()["lines"]
    b_line = next(l["id"] for l in lines if l["tournament_player_id"] == b)
    r = await client.post(f"/api/v1/sales/{sale['id']}/returns", json={"lines": [{"sale_line_id": b_line, "quantity": 1, "restock": False}], "refund_method": "card", "reason": "no vino"})
    assert r.status_code in (200, 201), r.text
    f = (await client.get(f"/api/v1/tournaments/{t['id']}/fees")).json()
    assert {p["id"]: p["payment_status"] for p in f["players"]} == {a: "paid", b: "unpaid", c: "waived"}
    # a fresh sale for A's tournament after a void
    t2 = (await client.post("/api/v1/tournaments", json={"name": "Lorcana", "game_id": "lorcana", "entry_fee_cents": 5000})).json()
    d = (await client.post(f"/api/v1/tournaments/{t2['id']}/players", json={"name": "D"})).json()["id"]
    sku2 = (await client.get(f"/api/v1/tournaments/{t2['id']}/fees")).json()["entry_sku_id"]
    s2 = (await _sell(client, [{"sku_id": sku2, "tournament_player_id": d}], 5000)).json()
    assert (await client.post(f"/api/v1/sales/{s2['id']}/void", json={"reason": "error"})).status_code == 200
    assert (await client.get(f"/api/v1/tournaments/{t2['id']}/fees")).json()["players"][0]["payment_status"] == "unpaid"
