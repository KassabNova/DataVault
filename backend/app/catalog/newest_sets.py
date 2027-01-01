"""E16: each game's newest main sets for the TCG menu, picked from the set data the daily syncs bring in.

A main set has >= 100 cards in the catalog, >= 1 sealed product, and a name that isn't a side product. The 3 newest
released ones are listed; a main set coming out within `menu_upcoming_days` is listed first as «Preventa» when the
store has one of its sealed products in stock. The owner can pin or hide sets per game (`menu_set_overrides`); a new
release needs no action. The result is cached in `menu_newest_sets` by the daily job `menu_newest_sets`.
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta

from sqlalchemy import func, select

from app.catalog.games import enabled_game_ids
from app.models.card import Card
from app.models.catalog import CatalogProduct
from app.models.game import CardSet
from app.models.sku import Sku
from app.settings_registry import get_setting, set_setting

LIMIT = 3
MIN_CARDS = 100
NEW_DAYS = 30
SIDE = re.compile(r"\b(tokens?|promos?|promotional|commander|bundles?|decks?|starter|kit|collection|celebration|"
                  r"miscellaneous|quest|release event|exclusives?|judge|art series|minigame|jumpstart|secret lair|mastery pack)\b", re.I)


def main_set(name: str, cards: int, sealed: int) -> bool:
    return cards >= MIN_CARDS and sealed >= 1 and not SIDE.search(name or "")


def _icon(s: CardSet) -> str | None:
    return f"/api/v1/public/catalog/set-icons/{s.icon_path}.svg" if s.icon_path else None


async def overrides(db) -> dict:
    try:
        raw = json.loads(await get_setting(db, "menu_set_overrides") or "{}")
    except ValueError:
        raw = {}
    return {g: {"pin": list(v.get("pin") or []), "hide": list(v.get("hide") or [])} for g, v in raw.items() if isinstance(v, dict)}


async def pick(db, game_id: str, today: date, ov: dict | None = None) -> list[dict]:
    ov = ov if ov is not None else (await overrides(db)).get(game_id, {"pin": [], "hide": []})
    upcoming = int(await get_setting(db, "menu_upcoming_days"))
    sets = (await db.execute(select(CardSet).where(CardSet.game_id == game_id, CardSet.released_at.is_not(None))
                             .order_by(CardSet.released_at.desc()))).scalars().all()
    cards = dict((await db.execute(select(Card.set_id, func.count()).where(Card.game_id == game_id)
                                   .group_by(Card.set_id))).all())
    sealed = dict((await db.execute(select(CatalogProduct.set_id, func.count()).where(CatalogProduct.game_id == game_id)
                                    .group_by(CatalogProduct.set_id))).all())
    in_stock = {sid for (sid,) in (await db.execute(
        select(CatalogProduct.set_id).join(Sku, Sku.catalog_product_id == CatalogProduct.id)
        .where(CatalogProduct.game_id == game_id, Sku.active.is_(True), Sku.quantity > Sku.reserved_quantity).distinct())).all()}
    hide, pins = set(ov.get("hide", [])), list(ov.get("pin", []))
    today_s, soon_s = today.isoformat(), (today + timedelta(days=upcoming)).isoformat()
    new_s = (today - timedelta(days=NEW_DAYS)).isoformat()

    def row(s: CardSet, badge: str | None) -> dict:
        return {"set_id": s.id, "slug": s.slug, "name": s.name, "code": s.code, "released_at": s.released_at,
                "icon": _icon(s), "badge": badge}

    by_id = {s.id: s for s in sets}
    preorder, released = [], []
    for s in sets:
        if s.id in hide or s.id in pins or not main_set(s.name, cards.get(s.id, 0), sealed.get(s.id, 0)):
            continue
        if s.released_at > today_s:
            if s.released_at <= soon_s and s.id in in_stock:
                preorder.append(row(s, "preventa"))
        elif len(released) < LIMIT:
            released.append(row(s, "nuevo" if s.released_at >= new_s else None))
    pinned = [row(by_id[p], "preventa" if by_id[p].released_at > today_s else "nuevo" if by_id[p].released_at >= new_s else None)
              for p in pins if p in by_id]
    # pins replace the oldest automatic picks, so the list stays short
    return preorder[:1] + pinned + released[: max(0, LIMIT - len(pinned))]


async def compute(db, today: date | None = None) -> dict:
    from app.store_time import today as store_today
    today = today or store_today()
    ov = await overrides(db)
    return {g: await pick(db, g, today, ov.get(g, {"pin": [], "hide": []})) for g in await enabled_game_ids(db)}


async def refresh(db, today: date | None = None) -> dict:
    """Recompute every enabled game's list and cache it. Caller commits."""
    out = await compute(db, today)
    await set_setting(db, "menu_newest_sets", json.dumps(out, ensure_ascii=False), "menu_newest_sets")
    return out


async def cached(db) -> dict:
    raw = await get_setting(db, "menu_newest_sets")
    if raw:
        try:
            return json.loads(raw)
        except ValueError:
            pass
    return await compute(db)           # not cached yet (before the first job run): computed, not stored
