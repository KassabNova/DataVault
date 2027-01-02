"""E14 online buylist: public offers without market prices, quotes, caps, «Buscamos», opening at the counter."""
import json
from datetime import datetime, timedelta

from app.buylist import online
from app.models.scan import BuylistQuote
from tests.test_tcgcsv import riftbound, run_sync, snapshot  # noqa: F401

CARD = "riftbound:ogn:001/298"
PW = "una-clave-segura"


async def _customer(anon, email="vende@x.mx"):
    reg = await anon.post("/api/v1/public/auth/register", json={"name": "Vera", "email": email, "password": PW, "accept_terms": True})
    anon.cookies.clear()
    return {"Authorization": f"Bearer {reg.json()['token']}"}


def _no_market(obj):
    s = json.dumps(obj)
    assert "market_cents" not in s and "market_mxn" not in s and '"basis"' not in s and "usd" not in s


async def test_offers_quote_caps_and_counter(riftbound, snapshot, tmp_path, client, anon, db, outbox):  # noqa: F811
    await run_sync(snapshot, tmp_path)
    counter = (await client.get(f"/api/v1/buylist/quote/{CARD}", params={"finish": "foil"})).json()
    off = (await anon.get(f"/api/v1/public/buylist/offer/{CARD}", params={"finish": "foil"})).json()
    _no_market(off)
    assert off["offer_cents"] == counter["offer_cents"] > 0 and off["max_quantity"] == 10      # online = counter (100 %)
    search = (await anon.get("/api/v1/public/buylist/offers", params={"q": "Blazing"})).json()
    _no_market(search)
    assert (await anon.get("/api/v1/public/buylist/offers")).status_code == 200
    # the list in the browser gets current prices without an account
    prices = (await anon.post("/api/v1/public/buylist/prices", json={"lines": [{"card_id": CARD, "finish": "foil"}]})).json()
    _no_market(prices)
    assert prices[0]["offer_cents"] == off["offer_cents"]

    line = {"card_id": CARD, "finish": "foil", "condition": "NM", "quantity": 2}
    assert (await anon.post("/api/v1/public/buylist/quotes", json={"lines": [line]})).status_code == 401   # account needed
    me = await _customer(anon)
    too_many = await anon.post("/api/v1/public/buylist/quotes", json={"lines": [dict(line, quantity=11)]}, headers=me)
    assert too_many.status_code == 422 and "máximo 10" in too_many.json()["detail"]
    r = await anon.post("/api/v1/public/buylist/quotes", json={"lines": [line], "note": "Vengo el sábado"}, headers=me)
    assert r.status_code == 201, r.text
    q = r.json()
    _no_market(q)
    assert q["status"] == "sent" and q["cash_total_cents"] == off["offer_cents"] * 2 and q["credit_total_cents"] > q["cash_total_cents"]
    valid = datetime.fromisoformat(q["valid_until"]) - datetime.utcnow()
    assert timedelta(days=2, hours=23) < valid <= timedelta(days=3)
    msg = outbox.messages()[-1]
    assert msg["X-Template"] == "buylist_quote" and f"#{q['id']}" in msg["Subject"]
    assert len((await anon.get("/api/v1/public/buylist/quotes", headers=me)).json()) == 1

    # staff find it and open it at the counter: quoted offer kept, today's shown by the trade-in's suggested price
    found = (await client.get("/api/v1/buylist/quotes", params={"q": "vende@"})).json()
    assert found["total"] == 1 and found["items"][0]["id"] == q["id"]
    detail = (await client.get(f"/api/v1/buylist/quotes/{q['id']}")).json()
    assert detail["lines"][0]["today_offer_cents"] == off["offer_cents"]
    opened = await client.post(f"/api/v1/buylist/quotes/{q['id']}/open")
    tid = opened.json()["trade_in_id"]
    t = (await client.get(f"/api/v1/trade-ins/{tid}")).json()
    assert t["quote_id"] == q["id"] and t["customer_id"] and t["lines"][0]["offer_cents"] == off["offer_cents"] and t["lines"][0]["quantity"] == 2
    assert (await client.post(f"/api/v1/buylist/quotes/{q['id']}/open")).json()["trade_in_id"] == tid      # same draft
    assert (await anon.post(f"/api/v1/public/buylist/quotes/{q['id']}/cancel", headers=me)).status_code == 409   # opened
    # cancelling the trade-in puts the quote back to «enviada»; accepting a new one closes it
    await client.post(f"/api/v1/trade-ins/{tid}/cancel")
    assert (await anon.get(f"/api/v1/public/buylist/quotes/{q['id']}", headers=me)).json()["status"] == "sent"
    tid2 = (await client.post(f"/api/v1/buylist/quotes/{q['id']}/open")).json()["trade_in_id"]
    assert tid2 != tid
    assert (await client.post(f"/api/v1/trade-ins/{tid2}/accept", json={"payout_method": "credit"})).status_code == 200
    assert (await anon.get(f"/api/v1/public/buylist/quotes/{q['id']}", headers=me)).json()["status"] == "accepted"


async def test_wanted_bonus_cap_pause_rate_limit_and_expiry(riftbound, snapshot, tmp_path, client, anon, db):  # noqa: F811
    await run_sync(snapshot, tmp_path)
    base = (await anon.get(f"/api/v1/public/buylist/offer/{CARD}", params={"finish": "foil"})).json()["offer_cents"]
    w = await client.post("/api/v1/buylist/wanted", json={"card_id": CARD, "bonus_pct": 20, "wanted_qty": 3, "note": "Para el torneo"})
    assert w.status_code == 201
    off = (await anon.get(f"/api/v1/public/buylist/offer/{CARD}", params={"finish": "foil"})).json()
    assert off["wanted_bonus_pct"] == 20 and off["max_quantity"] == 3 and off["offer_cents"] >= base * 120 // 100 - 100
    counter = (await client.get(f"/api/v1/buylist/quote/{CARD}", params={"finish": "foil"})).json()
    assert counter["offer_cents"] == off["offer_cents"]                                   # the bonus applies at the counter too
    wanted = (await anon.get("/api/v1/public/buylist/wanted")).json()
    assert wanted[0]["card_id"] == CARD and wanted[0]["bonus_pct"] == 20
    first = (await anon.get("/api/v1/public/buylist/offers")).json()["items"][0]
    assert first["card_id"] == CARD                                                        # «Buscamos» first
    me = await _customer(anon, "tope@x.mx")
    line = {"card_id": CARD, "finish": "foil", "quantity": 2}
    r = await anon.post("/api/v1/public/buylist/quotes", json={"lines": [line, dict(line, condition="LP")]}, headers=me)
    assert r.status_code == 422 and "máximo 3" in r.json()["detail"]                    # cap counts all lines of a card
    # rate limit: 5 a day
    await client.patch("/api/v1/admin/settings/buylist_quotes_per_day", json={"value": 1})
    assert (await anon.post("/api/v1/public/buylist/quotes", json={"lines": [line]}, headers=me)).status_code == 201
    r = await anon.post("/api/v1/public/buylist/quotes", json={"lines": [line]}, headers=me)
    assert r.status_code == 422 and "mañana" in r.json()["detail"]
    # expiry
    n = await online.expire(db, datetime.utcnow() + timedelta(days=4))
    await db.commit()
    assert n == 1 and (await db.get(BuylistQuote, 1)).status == "expired"
    # pause
    await client.patch("/api/v1/admin/settings/buylist_online_enabled", json={"value": False})
    assert (await anon.get("/api/v1/public/buylist/offers")).status_code == 409
    assert (await anon.get("/api/v1/public/buylist/status")).json()["enabled"] is False
    assert (await client.delete(f"/api/v1/buylist/wanted/{w.json()['id']}")).status_code == 204


async def test_wanted_full_market(riftbound, snapshot, tmp_path, client, anon, db):  # noqa: F811
    await run_sync(snapshot, tmp_path)
    market = (await client.get(f"/api/v1/buylist/quote/{CARD}", params={"finish": "foil"})).json()["market_cents"]
    assert (await client.post("/api/v1/buylist/wanted", json={"card_id": CARD, "full_market": True, "bonus_pct": 20})).status_code == 201
    off = (await anon.get(f"/api/v1/public/buylist/offer/{CARD}", params={"finish": "foil"})).json()
    assert off["full_market"] and off["wanted_bonus_pct"] == 0
    assert off["offer_cents"] == market - market % 100 and off["credit_offer_cents"] == off["offer_cents"]   # credit = cash
    lp = (await anon.get(f"/api/v1/public/buylist/offer/{CARD}", params={"finish": "foil", "condition": "LP"})).json()
    assert lp["offer_cents"] < off["offer_cents"]                                         # condition % still applies
    # mixed trade-in: the full-market line gets no credit bonus, others get 115 %
    t = (await client.post("/api/v1/trade-ins", json={"lines": [
        {"card_id": CARD, "finish": "foil", "quantity": 1, "offer_cents": 1000},
        {"card_id": "riftbound:ogn:002/298", "finish": "normal", "quantity": 1, "offer_cents": 1000}]})).json()
    assert t["credit_offer_cents"] == 1000 + 1150


async def test_other_finishes_reverse_and_cold(db, client, anon):
    """Pokémon reverse holo and Lorcana cold foil can be quoted online and bought at the counter."""
    from datetime import datetime
    from app.models.card import Card
    from app.models.catalog import CurrentPrice
    from app.models.game import CardSet, Game
    for gid in ("pokemon", "lorcana"):
        g = await db.get(Game, gid)
        if g is None:
            db.add(Game(id=gid, name=gid, catalog_source="tcgcsv", price_source="tcgcsv", enabled=True))
        else:
            g.enabled = True
        db.add(CardSet(id=f"{gid}:fx", game_id=gid, code="fx", name="FX"))
        db.add(Card(id=f"{gid}:fx:1", game_id=gid, set_id=f"{gid}:fx", collector_number="1", name_en="Uno"))
    for cid, fin in (("pokemon:fx:1", "reverse"), ("lorcana:fx:1", "cold")):
        db.add(CurrentPrice(subject_type="card", subject_id=cid, finish=fin, source="tcgcsv", market_cents=1000,
                            currency="USD", fetched_at=datetime.utcnow(), stale=False))
    await db.commit()
    off = (await anon.get("/api/v1/public/buylist/offer/pokemon:fx:1", params={"finish": "reverse"})).json()
    assert off["offer_cents"] > 0
    tiles = (await anon.get("/api/v1/public/buylist/offers", params={"q": "Uno", "game": "lorcana"})).json()["items"]
    assert [o["finish"] for o in tiles[0]["options"]] == ["cold"]
    t = await client.post("/api/v1/trade-ins", json={"lines": [{"card_id": "lorcana:fx:1", "finish": "cold", "quantity": 1}]})
    assert t.status_code == 201, t.text
    assert t.json()["lines"][0]["finish"] == "cold" and t.json()["lines"][0]["offer_cents"] > 0
