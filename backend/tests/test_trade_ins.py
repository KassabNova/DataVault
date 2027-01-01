"""E6 tasks 3–4: buylist offers and trade-ins."""
import pytest

from app.buylist.offers import OfferParams, credit_total, unit_offer
from app.services.trade_ins import scaled_costs
from tests.test_tcgcsv import riftbound, run_sync, snapshot  # noqa: F401

CARD = "riftbound:ogn:001/298"  # has a foil market price in the snapshot


def test_offer_math():
    p = OfferParams(buy_bp=5500, condition_pct=85, language_pct=100, round_cents=100)
    assert unit_offer(10000, p) == 4600          # 100.00 × .55 × .85 = 46.75 → down to $46
    assert unit_offer(None, p) == 0 and unit_offer(0, p) == 0
    assert unit_offer(10000, OfferParams(5500, 100, 80, 1)) == 4400
    assert credit_total(10000, 130) == 13000
    assert scaled_costs([(4600, 2), (1000, 1)], 10200) == [4600, 1000]
    assert scaled_costs([(4600, 2), (1000, 1)], 9000) == [4058, 882]
    assert sum(c * q for c, (_, q) in zip(scaled_costs([(4600, 2), (1000, 1)], 9000), [(0, 2), (0, 1)])) <= 9000


async def test_quote_uses_rule_condition_and_exclusion(riftbound, snapshot, tmp_path, client):  # noqa: F811
    await run_sync(snapshot, tmp_path)
    nm = (await client.get(f"/api/v1/buylist/quote/{CARD}", params={"finish": "foil"})).json()
    lp = (await client.get(f"/api/v1/buylist/quote/{CARD}", params={"finish": "foil", "condition": "LP"})).json()
    assert nm["market_cents"] and 0 < lp["offer_cents"] <= nm["offer_cents"] <= nm["market_cents"]
    assert nm["offer_cents"] % 100 == 0 and nm["credit_offer_cents"] >= nm["offer_cents"]
    r = await client.post("/api/v1/buylist/exclusions", json={"game_id": "riftbound", "reason": "No compramos Riftbound"})
    assert r.status_code == 201
    ex = (await client.get(f"/api/v1/buylist/quote/{CARD}", params={"finish": "foil"})).json()
    assert ex["offer_cents"] == 0 and ex["excluded_reason"] == "No compramos Riftbound"
    await client.delete(f"/api/v1/buylist/exclusions/{r.json()['id']}")
    assert (await client.get(f"/api/v1/buylist/quote/{CARD}", params={"finish": "foil"})).json()["offer_cents"] > 0


async def test_draft_accept_cash_receives_stock_at_paid_cost(riftbound, snapshot, tmp_path, client):  # noqa: F811
    await run_sync(snapshot, tmp_path)
    t = (await client.post("/api/v1/trade-ins", json={"seller_name": "Luis", "lines": [
        {"card_id": CARD, "finish": "foil", "quantity": 2},
        {"card_id": CARD, "condition": "LP", "quantity": 1, "offer_cents": 1000}]})).json()
    assert t["status"] == "draft" and t["seller_name"] == "Luis" and len(t["lines"]) == 2
    assert t["lines"][1]["edited"] and t["cash_offer_cents"] == t["lines"][0]["offer_cents"] * 2 + 1000
    r = await client.post(f"/api/v1/trade-ins/{t['id']}/accept", json={"payout_method": "cash"})
    assert r.status_code == 409 and "abre la caja" in r.json()["detail"]
    await client.post("/api/v1/shifts", json={"opening_cash_cents": 100000})
    total = t["cash_offer_cents"] - 100  # staff rounds the total down at the counter
    r = await client.post(f"/api/v1/trade-ins/{t['id']}/accept", json={"payout_method": "cash", "total_cents": total})
    assert r.status_code == 200, r.text
    done = r.json()
    assert done["status"] == "accepted" and done["total_payout_cents"] == total and all(l["sku_id"] for l in done["lines"])
    shift = (await client.get("/api/v1/shifts/current")).json()["shift"]
    assert shift["expected_cash_cents"] == 100000 - total
    assert shift["movements"][0]["reason"] == f"Compra de cartas #{t['id']}"
    sku = (await client.get(f"/api/v1/skus/{done['lines'][0]['sku_id']}")).json()
    assert sku["quantity"] == 2 and sku["movements"][0]["reason"] == "trade_in"
    assert sku["cost_cents"] <= done["lines"][0]["offer_cents"]
    assert (await client.put(f"/api/v1/trade-ins/{t['id']}", json={"notes": "x"})).status_code == 409
    listed = (await client.get("/api/v1/trade-ins", params={"status": "accepted"})).json()
    assert listed["total"] == 1 and listed["items"][0]["units"] == 3


async def test_transfer_credit_flags_and_cancel(riftbound, snapshot, tmp_path, client):  # noqa: F811
    await run_sync(snapshot, tmp_path)
    t = (await client.post("/api/v1/trade-ins", json={"lines": [{"card_id": CARD, "offer_cents": 25000}]})).json()
    assert t["lines"][0]["flagged"] and t["flagged_count"] == 1
    r = await client.post(f"/api/v1/trade-ins/{t['id']}/accept", json={"payout_method": "credit"})
    assert r.status_code == 409 and "cliente" in r.json()["detail"]
    r = await client.post(f"/api/v1/trade-ins/{t['id']}/accept", json={"payout_method": "transfer"})
    assert r.status_code == 409 and "revisar" in r.json()["detail"]
    r = await client.post(f"/api/v1/trade-ins/{t['id']}/accept",
                          json={"payout_method": "transfer", "reference": "SPEI 123", "flags_checked": True})
    assert r.status_code == 200 and r.json()["payout_reference"] == "SPEI 123"

    empty = (await client.post("/api/v1/trade-ins")).json()
    assert (await client.post(f"/api/v1/trade-ins/{empty['id']}/accept", json={"payout_method": "transfer"})).status_code == 409
    assert (await client.post(f"/api/v1/trade-ins/{empty['id']}/cancel")).json()["status"] == "cancelled"
    assert (await client.post(f"/api/v1/trade-ins/{empty['id']}/cancel")).status_code == 409


async def test_exclusions_owner_only(anon, db):
    from app.services import accounts
    await accounts.create_staff(db, "E", "emp@s7.mx", "employee", password="clave-larga-123")
    await db.commit()
    tok = (await anon.post("/api/v1/public/auth/login", json={"email": "emp@s7.mx", "password": "clave-larga-123"})).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    assert (await anon.post("/api/v1/buylist/exclusions", headers=h, json={"game_id": "mtg", "reason": "no"})).status_code == 403
    assert (await anon.get("/api/v1/buylist/exclusions", headers=h)).status_code == 200


async def test_store_credit_payout_posts_ledger_and_costs_cash_equivalent(riftbound, snapshot, tmp_path, client):  # noqa: F811
    await run_sync(snapshot, tmp_path)
    m = (await client.post("/api/v1/customers", json={"name": "Mariana", "email": "m@x.mx"})).json()
    t = (await client.post("/api/v1/trade-ins", json={"customer_id": m["id"], "lines": [{"card_id": CARD, "quantity": 2, "offer_cents": 5000}]})).json()
    assert t["customer"]["id"] == m["id"] and t["seller_name"] == "Mariana" and t["credit_offer_cents"] == 11500
    done = (await client.post(f"/api/v1/trade-ins/{t['id']}/accept", json={"payout_method": "credit"})).json()
    assert done["total_payout_cents"] == 11500 and done["payout_method"] == "credit"
    c = (await client.get(f"/api/v1/customers/{m['id']}")).json()
    assert c["credit_cents"] == 11500
    led = (await client.get(f"/api/v1/customers/{m['id']}/ledger")).json()
    assert led[0]["reason"] == "trade_in" and led[0]["ref_id"] == t["id"]
    sku = (await client.get(f"/api/v1/skus/{done['lines'][0]['sku_id']}")).json()
    assert sku["cost_cents"] == 5000  # cash equivalent, not the 115 % credit
    assert (await client.get("/api/v1/shifts/current")).json()["shift"] is None  # no drawer needed
