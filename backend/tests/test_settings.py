"""E0 task 3: settings store (R7) and money helpers."""
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.models.audit import AuditLog
from app.money import apply_rate, from_cents, to_cents
from app.settings_registry import get_setting


# --- money ---

@pytest.mark.parametrize("raw, cents", [
    ("12.34", 1234), ("0.005", 1), ("0.004", 0), ("1", 100), (Decimal("2.675"), 268),
    (0.1, 10), ("", None), (None, None), ("  9.99 ", 999),
])
def test_to_cents(raw, cents):
    assert to_cents(raw) == cents


def test_to_cents_rejects_garbage():
    with pytest.raises(ValueError):
        to_cents("abc")


def test_from_cents_and_apply_rate():
    assert from_cents(1999) == Decimal("19.99")
    assert apply_rate(1000, "17.5") == 17500
    assert apply_rate(333, Decimal("17.25")) == 5744   # 5744.25 → 5744
    assert apply_rate(None, "17.5") is None


# --- settings ---

async def test_default_exchange_rate(db):
    assert await get_setting(db, "usd_to_mxn") == Decimal("17.50")


async def test_list_settings_has_defaults(client):
    resp = await client.get("/api/v1/admin/settings")
    assert resp.status_code == 200
    rate = next(s for s in resp.json() if s["key"] == "usd_to_mxn")
    assert rate["value"] == "17.50" and rate["overridden"] is False and rate["updated_at"] is None


async def test_update_exchange_rate_persists_and_is_audited(client, db):
    resp = await client.patch("/api/v1/admin/settings/usd_to_mxn", json={"value": "18.25"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["value"] == "18.25" and body["overridden"] is True and body["updated_at"]
    assert await get_setting(db, "usd_to_mxn") == Decimal("18.25")
    log = (await db.execute(select(AuditLog).where(AuditLog.entity_type == "setting"))).scalars().all()
    assert len(log) == 1 and "18.25" in log[0].changes


async def test_unchanged_value_is_not_audited(client, db):
    await client.patch("/api/v1/admin/settings/usd_to_mxn", json={"value": "17.50"})
    log = (await db.execute(select(AuditLog).where(AuditLog.entity_type == "setting"))).scalars().all()
    assert log == []


@pytest.mark.parametrize("value", ["abc", "0.5", "150", "NaN", None])
async def test_invalid_exchange_rate_rejected(client, db, value):
    resp = await client.patch("/api/v1/admin/settings/usd_to_mxn", json={"value": value})
    assert resp.status_code == 422
    assert await get_setting(db, "usd_to_mxn") == Decimal("17.50")


async def test_choice_setting_validated(client):
    assert (await client.patch("/api/v1/admin/settings/default_locale", json={"value": "fr"})).status_code == 422
    assert (await client.patch("/api/v1/admin/settings/default_locale", json={"value": "en"})).status_code == 200


async def test_unknown_setting_404(client):
    assert (await client.patch("/api/v1/admin/settings/secret_key", json={"value": "x"})).status_code == 404


async def test_store_prices_use_the_setting(client, db):
    """The pricing service reads the rate from the settings store, not config."""
    from app.models.card import Card
    from app.models.game import CardSet, Game
    from datetime import datetime
    from app.models.catalog import CurrentPrice
    from app.services.pricing import calculate_store_prices

    db.add_all([Game(id="mtg", name="Magic", price_source="scryfall"), CardSet(id="mtg:x", game_id="mtg", code="x", name="X"),
                Card(id="mtg:x:1", game_id="mtg", set_id="mtg:x", collector_number="1", name_en="A"),
                CurrentPrice(subject_type="card", subject_id="mtg:x:1", finish="normal", source="scryfall", market_cents=1000,
                             currency="USD", fetched_at=datetime.utcnow(), stale=False)])
    await db.commit()
    await client.patch("/api/v1/admin/settings/usd_to_mxn", json={"value": "20"})

    prices = await calculate_store_prices(db, "mtg:x:1", "mtg", None)

    assert prices["market_price"] == 200.0


async def test_buylist_credit_bonus_setting(client, db):
    assert await get_setting(db, "buylist_credit_bonus_pct") == 130
    assert (await client.patch("/api/v1/admin/settings/buylist_credit_bonus_pct", json={"value": 125})).status_code == 200
    assert (await client.patch("/api/v1/admin/settings/buylist_credit_bonus_pct", json={"value": 90})).status_code == 422
    assert await get_setting(db, "buylist_credit_bonus_pct") == 125
