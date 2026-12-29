"""E4 task 5: catalog API with current prices."""
import pytest

from tests.test_tcgcsv import riftbound, run_sync, snapshot  # noqa: F401  (fixtures)


@pytest.fixture
async def synced(riftbound, snapshot, tmp_path):  # noqa: F811
    await run_sync(snapshot, tmp_path)


async def test_sets_list(synced, client):
    sets = (await client.get("/api/v1/sets", params={"game": "riftbound"})).json()
    by_abbr = {s["abbreviation"]: s for s in sets}
    assert len(sets) == 16
    assert by_abbr["RAD"]["cards"] > 200 and by_abbr["LGC"]["sealed"] > 0


async def test_browse_by_price_shows_effective_prices(synced, client):
    cards = (await client.get("/api/v1/cards/browse", params={"game": "riftbound", "sort": "price", "per_page": 5})).json()
    assert len(cards) == 5
    top = cards[0]
    assert top["prices"] and top["prices"][0]["mxn_cents"] > 100_000


async def test_card_prices_detail(synced, client):
    card = (await client.get("/api/v1/cards/browse", params={"game": "riftbound", "set_id": "riftbound:ogn"})).json()[0]
    resp = await client.get(f"/api/v1/cards/{card['id']}/prices")
    body = resp.json()
    assert resp.status_code == 200 and body["usd_to_mxn"] == "17.50"
    assert {r["finish"] for r in body["rows"]} <= {"normal", "foil"}
    row = body["rows"][0]
    assert set(row["mxn_cents"]) == {"low", "mid", "high", "market"}


async def test_exchange_rate_change_applies_to_prices(synced, client):
    card = (await client.get("/api/v1/cards/browse", params={"game": "riftbound", "sort": "price", "per_page": 1})).json()[0]
    before = card["prices"][0]
    await client.patch("/api/v1/admin/settings/usd_to_mxn", json={"value": "20"})
    after = (await client.get("/api/v1/cards/browse", params={"game": "riftbound", "sort": "price", "per_page": 1})).json()[0]["prices"][0]
    assert after["usd_cents"] == before["usd_cents"]
    assert after["mxn_cents"] == before["usd_cents"] * 20


async def test_search_includes_prices_and_hides_delisted(synced, client):
    found = (await client.get("/api/v1/cards/search", params={"q": "Blazing Scorcher", "game": "riftbound"})).json()
    assert found and all("prices" in c for c in found)
    sealed = (await client.get("/api/v1/cards/search", params={"q": "Booster Display", "game": "riftbound"})).json()
    assert sealed == []


async def test_sealed_catalog(synced, client):
    types = {t["product_type"]: t["count"] for t in (await client.get("/api/v1/catalog-products/types", params={"game": "riftbound"})).json()}
    assert types["case"] == 12 and "unclassified" not in types
    boxes = (await client.get("/api/v1/catalog-products", params={"game": "riftbound", "product_type": "box"})).json()
    assert len(boxes) == types["box"]
    assert all(b["image_url"] is None or b["image_url"].endswith("_in_1000x1000.jpg") for b in boxes)
    assert any(b["image_url"] for b in boxes)
    assert any(b["price"] and b["price"]["mxn_cents"] for b in boxes)


async def test_kiosk_lookup_uses_effective_price(synced, client):
    card = (await client.get("/api/v1/cards/browse", params={"game": "riftbound", "sort": "price", "per_page": 1})).json()[0]
    lookup = (await client.get("/api/v1/prices/lookup", params={"card_id": card["id"]})).json()
    normal = next((p for p in card["prices"] if p["finish"] == "normal"), card["prices"][0])
    assert lookup["store"]["source"] == "tcgcsv"
    assert abs(lookup["store"]["market_price"] * 100 - normal["mxn_cents"]) <= 1
