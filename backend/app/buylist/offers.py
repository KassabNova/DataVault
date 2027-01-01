"""Buylist offer math (E6 R2.2–R2.3, R2.6, R2.8). Integer cents throughout.

    market_mxn = effective market price (E4) for card + finish, USD → MXN
    offer      = market_mxn × rule buy multiplier (default 55 %)
                 × condition % × language %   (non-English only)
                 rounded DOWN to the buylist step (default $1)
    credit     = round(cash total × credit bonus %)

A card or game on the exclusion list gets a $0 offer with the reason.
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card import Card
from app.models.catalog import CurrentPrice
from app.models.game import Game
from app.models.scan import BuylistExclusion
from app.money import apply_rate
from app.pricing.effective import pick
from app.services.pricing import get_applicable_rule
from app.settings_registry import get_setting

CONDITIONS = ("NM", "LP", "MP", "HP", "DMG")


@dataclass(frozen=True)
class OfferParams:
    buy_bp: int
    condition_pct: int
    language_pct: int
    round_cents: int


def unit_offer(market_mxn_cents: int | None, p: OfferParams) -> int:
    """Pure: per-unit cash offer in cents, rounded down to the step."""
    if not market_mxn_cents or market_mxn_cents <= 0:
        return 0
    raw = market_mxn_cents * p.buy_bp * p.condition_pct * p.language_pct // (10000 * 100 * 100)
    return raw - raw % p.round_cents


def credit_total(cash_cents: int, bonus_pct: int) -> int:
    return (cash_cents * bonus_pct + 50) // 100


@dataclass
class Quote:
    card_id: str
    name: str
    market_cents: int | None
    suggested_cents: int
    flagged: bool
    excluded_reason: str | None
    basis: str | None
    wanted_bonus_pct: int = 0        # E14 R4 «Buscamos»
    wanted_qty: int | None = None
    full_market: bool = False        # «Buscamos» at full market: 100 % in cash, and credit = cash


async def exclusion_for(db: AsyncSession, card: Card) -> str | None:
    rows = (await db.execute(select(BuylistExclusion).where(
        (BuylistExclusion.card_id == card.id) | (BuylistExclusion.game_id == card.game_id)))).scalars().all()
    by_card = next((r for r in rows if r.card_id), None)  # a card rule wins over its game's
    return (by_card or (rows[0] if rows else None)).reason if rows else None


async def quote(db: AsyncSession, card_id: str, condition: str = "NM", language: str = "en",
                finish: str = "normal") -> Quote:
    card = await db.get(Card, card_id)
    if card is None:
        raise LookupError(f"card {card_id} not found")
    condition = condition.upper()
    if condition not in CONDITIONS:
        raise ValueError(f"condición inválida: {condition}")
    game = await db.get(Game, card.game_id)
    rows = (await db.execute(select(CurrentPrice).where(
        CurrentPrice.subject_type == "card", CurrentPrice.subject_id == card_id))).scalars().all()
    eff = next((p for p in pick(rows, bool(game and game.price_source == "scryfall")) if p.finish == finish), None)
    market = apply_rate(eff.usd_cents, await get_setting(db, "usd_to_mxn")) if eff else None
    excluded = await exclusion_for(db, card)
    if excluded:
        suggested = 0
    else:
        rule = await get_applicable_rule(db, card.id, card.game_id, card.rarity)
        params = OfferParams(
            buy_bp=rule.buy_multiplier_bp if rule else int(await get_setting(db, "buylist_default_buy_pct")) * 100,
            condition_pct=int(await get_setting(db, f"buylist_condition_{condition.lower()}_pct")),
            language_pct=100 if language.lower() == "en" else int(await get_setting(db, "buylist_non_english_pct")),
            round_cents=int(await get_setting(db, "buylist_round_cents")))
        suggested = unit_offer(market, params)
    w = None if excluded else await wanted_for(db, card)
    if w and w.full_market:
        suggested = unit_offer(market, OfferParams(10000, params.condition_pct, params.language_pct, params.round_cents))
    elif w and w.bonus_pct and suggested:
        step = int(await get_setting(db, "buylist_round_cents"))
        suggested = suggested * (100 + w.bonus_pct) // 100
        suggested -= suggested % step
    return Quote(card.id, card.name_en, market, suggested,
                 flagged=suggested >= int(await get_setting(db, "buylist_flag_cents")) > 0,
                 excluded_reason=excluded, basis=eff.basis if eff else None,
                 wanted_bonus_pct=w.bonus_pct if w and not w.full_market else 0, wanted_qty=w.wanted_qty if w else None,
                 full_market=bool(w and w.full_market))


async def credit_pct(db: AsyncSession, card_id: str) -> int:
    """Store credit as % of the cash offer for this card: the bonus setting, or 100 for «Buscamos» at full market."""
    card = await db.get(Card, card_id)
    w = await wanted_for(db, card) if card else None
    return 100 if w and w.full_market else int(await get_setting(db, "buylist_credit_bonus_pct"))


async def wanted_for(db: AsyncSession, card: Card):
    """The «Buscamos» entry for a card: its own, else its set's."""
    from app.models.scan import BuylistWanted
    rows = (await db.execute(select(BuylistWanted).where(
        (BuylistWanted.card_id == card.id) | (BuylistWanted.set_id == card.set_id)))).scalars().all()
    return next((r for r in rows if r.card_id), None) or (rows[0] if rows else None)
