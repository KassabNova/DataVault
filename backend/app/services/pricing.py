"""Pricing rules engine - calculates store sell/buy prices from market data."""
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.settings_registry import get_setting
from app.models.price import PriceRecord, PricingRule


async def get_latest_price(db: AsyncSession, card_id: str, currency: str = "USD") -> PriceRecord | None:
    """Get most recent price record for a card."""
    result = await db.execute(
        select(PriceRecord)
        .where(PriceRecord.card_id == card_id, PriceRecord.currency == currency)
        .order_by(desc(PriceRecord.fetched_at))
        .limit(1)
    )
    return result.scalar_one_or_none()


def rule_score(r: PricingRule) -> tuple[int, int]:
    """More specific wins: a card, then a category (sellado, juegos de mesa…), then a game, then a rarity."""
    return ((1000 if r.card_id else 0) + (100 if r.category_id else 0) + (50 if r.game_id else 0)
            + (10 if r.rarity else 0), r.priority)


async def get_applicable_rule(db: AsyncSession, card_id: str, game_id: str, rarity: str | None,
                              category_id: str = "single") -> PricingRule | None:
    """The most specific pricing rule for a card (category "single") or a product of `category_id`."""
    best = None
    for r in (await db.execute(select(PricingRule))).scalars():
        if r.card_id:
            if not card_id or r.card_id != card_id:
                continue
        elif (r.game_id not in (None, game_id) or r.rarity not in (None, rarity)
              or r.category_id not in (None, category_id)):
            continue
        if best is None or rule_score(r) > rule_score(best):
            best = r
    return best


async def _effective_market_usd(db: AsyncSession, card_id: str, game_id: str) -> tuple[float, str] | None:
    """Normal-finish effective price from current_price (E4), in USD."""
    from app.models.catalog import CurrentPrice
    from app.models.game import Game
    from app.pricing.effective import pick

    rows = (await db.execute(select(CurrentPrice).where(
        CurrentPrice.subject_type == "card", CurrentPrice.subject_id == card_id))).scalars().all()
    if not rows:
        return None
    game = await db.get(Game, game_id)
    picked = pick(rows, prefer_scryfall=bool(game and game.price_source == "scryfall"))
    if not picked:
        return None
    best = next((p for p in picked if p.finish == "normal"), picked[0])
    return best.usd_cents / 100, best.source


async def calculate_store_prices(db: AsyncSession, card_id: str, game_id: str, rarity: str | None) -> dict:
    """Calculate sell and buy prices based on market data + rules.

    Uses the E4 effective price when the card has current prices, otherwise the
    old price_record history (removed in E4 task 11)."""
    effective = await _effective_market_usd(db, card_id, game_id)
    if effective is not None:
        market, currency, source = effective[0], "USD", effective[1]
    else:
        price = await get_latest_price(db, card_id)
        if not price or not price.price_market:
            return {"sell_price": None, "buy_price": None, "market_price": None, "currency": "MXN"}
        market, currency, source = price.price_market, price.currency, price.source

    rule = await get_applicable_rule(db, card_id, game_id, rarity)
    usd_to_mxn = float(await get_setting(db, "usd_to_mxn"))
    if currency == "USD":
        market_mxn = market * usd_to_mxn
    elif currency == "EUR":
        market_mxn = market * usd_to_mxn * 1.08  # rough EUR->MXN
    else:
        market_mxn = market

    sell_mult = rule.sell_multiplier_bp / 10000 if rule else 1.10
    buy_mult = rule.buy_multiplier_bp / 10000 if rule else 0.60
    return {
        "market_price": round(market_mxn, 2),
        "sell_price": round(market_mxn * sell_mult, 2),
        "buy_price": round(market_mxn * buy_mult, 2),
        "currency": "MXN",
        "source": source,
        "source_currency": currency,
        "source_price": market,
    }
