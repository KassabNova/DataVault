"""E11 task 4: stock alerts («Avísame»)."""
from app.models.card import Card
from app.models.customer import StockAlert
from app.models.game import CardSet, Game
from app.services import stock_alerts

PW = "una-clave-segura"


async def _setup(db):
    g = await db.get(Game, "riftbound")
    if g is None:
        db.add(Game(id="riftbound", name="Riftbound", catalog_source="tcgcsv", price_source="tcgcsv", enabled=True))
    else:
        g.enabled = True
    db.add(CardSet(id="riftbound:al1", game_id="riftbound", code="al1", name="Alertas"))
    grp = "riftbound:jinx"
    db.add_all([Card(id="riftbound:al1:1", game_id="riftbound", set_id="riftbound:al1", collector_number="1", name_en="Jinx", print_group=grp),
                Card(id="riftbound:al1:2", game_id="riftbound", set_id="riftbound:al1", collector_number="2", name_en="Jinx (Alternate Art)",
                     print_group=grp, treatment="Alternate Art", treatment_tags='["alternate_art"]'),
                Card(id="riftbound:al1:3", game_id="riftbound", set_id="riftbound:al1", collector_number="3", name_en="Jinx (Serialized)",
                     print_group=grp, treatment="Serialized", treatment_tags='["serialized"]'),
                Card(id="riftbound:al1:4", game_id="riftbound", set_id="riftbound:al1", collector_number="4", name_en="Jinx (Overnumbered)",
                     print_group=grp, treatment="Overnumbered", treatment_tags='["overnumbered"]')])
    await db.commit()


async def _stock(client, card_id, finish, cents, qty=1):
    r = await client.post("/api/v1/skus", json={"source": "card", "card_id": card_id, "condition": "NM", "language": "en",
                                                "finish": finish, "shelf_price_cents": cents, "quantity": qty})
    assert r.status_code == 201, r.text
    await client.patch(f"/api/v1/skus/{r.json()['id']}", json={"available_online": True, "online_quantity": qty})


async def test_alerts_flow(client, anon, db, outbox):
    await _setup(db)
    await _stock(client, "riftbound:al1:1", "normal", 5000)              # already in stock: doesn't count
    reg = await anon.post("/api/v1/public/auth/register", json={"name": "Ana López", "email": "ana@x.mx", "password": PW, "accept_terms": True})
    me = {"Authorization": f"Bearer {reg.json()['token']}"}
    a1 = await anon.post("/api/v1/public/me/alerts", json={"card_id": "riftbound:al1:1", "finish": "foil"}, headers=me)
    a2 = await anon.post("/api/v1/public/me/alerts", json={"card_id": "riftbound:al1:1", "any_printing": True}, headers=me)
    assert a1.status_code == a2.status_code == 201 and a2.json()["any_printing"] and a2.json()["name"] == "Jinx"
    again = await anon.post("/api/v1/public/me/alerts", json={"card_id": "riftbound:al1:2", "any_printing": True, "max_price_cents": 50000}, headers=me)
    assert again.json()["id"] == a2.json()["id"] and again.json()["max_price_cents"] == 50000      # same group: updated
    assert (await anon.post("/api/v1/public/me/alerts", json={"card_id": "riftbound:al1:1", "finish": "zzz"}, headers=me)).status_code == 400
    anon.cookies.clear()                                                  # register also set a session cookie
    assert (await anon.post("/api/v1/public/me/alerts", json={"card_id": "riftbound:al1:1", "finish": "foil"})).status_code == 401
    assert len((await anon.get("/api/v1/public/me/alerts", headers=me)).json()) == 2

    assert (await stock_alerts.run(db))["emails"] == 0                    # nothing new yet
    await db.commit()
    await _stock(client, "riftbound:al1:1", "foil", 9000)                 # the variant alert
    await _stock(client, "riftbound:al1:2", "normal", 12000)              # any printing
    await _stock(client, "riftbound:al1:3", "normal", 14000)              # serialized: left out
    await _stock(client, "riftbound:al1:4", "normal", 60000)              # over max price 500 (and over 3× the cheapest)
    demand = (await client.get("/api/v1/customers/stock-alerts/demand")).json()
    assert {(d["card_id"], d["finish"], d["customers"]) for d in demand} == {("riftbound:al1:1", "foil", 1), ("riftbound:al1:1", None, 1)}

    r = await stock_alerts.run(db)
    await db.commit()
    assert (r["emails"], r["alerts_notified"]) == (1, 2)
    msg = outbox.messages()[-1]
    body = msg.get_body(("plain",)).get_content()
    assert msg["To"] == "ana@x.mx" and msg["Subject"].startswith("Llegó Jinx y 1 más")
    assert "Jinx (AL1 1 / Foil) · $90.00" in body and "Jinx (Alternate Art) (AL1 2) · $120.00" in body
    assert body.count("Jinx (AL1 1 / Foil)") == 1                       # matched by both alerts, listed once
    assert "Serialized" not in body and "Overnumbered" not in body and "/avisos/quitar?t=" in body
    assert (await stock_alerts.run(db))["emails"] == 0                    # closed until renewed
    listed = (await anon.get("/api/v1/public/me/alerts", headers=me)).json()
    assert all(x["notified_at"] for x in listed)

    # renew; remove by the email link; and by Mi cuenta
    renew = (await anon.post("/api/v1/public/me/alerts", json={"card_id": "riftbound:al1:4", "finish": "normal"}, headers=me)).json()
    tok = stock_alerts.remove_token(renew["id"])
    assert (await anon.post("/api/v1/public/stock-alerts/remove", json={"t": tok})).json()["ok"]
    assert (await anon.post("/api/v1/public/stock-alerts/remove", json={"t": tok[:-1] + "x"})).status_code == 400
    assert (await db.get(StockAlert, renew["id"])).removed_at is not None
    assert (await anon.delete(f"/api/v1/public/me/alerts/{a1.json()['id']}", headers=me)).status_code == 204
    assert len((await anon.get("/api/v1/public/me/alerts", headers=me)).json()) == 1
    assert (await client.get("/api/v1/customers/stock-alerts/demand", headers={"Authorization": ""})).status_code == 401
