"""One-time Riftbound data fixes for the TCGCSV catalog switch (E4 R6.4)."""
from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card import Card
from app.models.game import CardSet
from app.models.inventory import InventoryItem

OLD_ID = re.compile(r"^riftbound:([a-z]+):(\d+)$")


async def remap_old_inventory_ids(db: AsyncSession) -> tuple[list[tuple[str, str]], list[str]]:
    """Point inventory rows that use old IDs like `riftbound:ogn:160` at the
    real card (set abbreviation OGN, number 160/...). Returns (remapped, unmatched).
    Rows that collide with an existing row for the same card/condition/language/
    finish are merged into it. Caller commits."""
    items = (await db.execute(select(InventoryItem).where(InventoryItem.card_id.like("riftbound:%")))).scalars().all()
    known = {cid for (cid,) in (await db.execute(select(Card.id).where(Card.game_id == "riftbound"))).all()}
    remapped, unmatched = [], []
    for item in items:
        if item.card_id in known:
            continue
        m = OLD_ID.match(item.card_id)
        if not m:
            unmatched.append(item.card_id)
            continue
        abbr, n = m.group(1).upper(), int(m.group(2))
        card = (await db.execute(
            select(Card).join(CardSet, CardSet.id == Card.set_id)
            .where(Card.game_id == "riftbound", CardSet.abbreviation == abbr,
                   Card.collector_number.like(f"{n:03d}/%"), Card.delisted_at.is_(None))
            .order_by(Card.collector_number)
        )).scalars().first()
        if card is None:
            unmatched.append(item.card_id)
            continue
        twin = (await db.execute(select(InventoryItem).where(
            InventoryItem.card_id == card.id, InventoryItem.condition == item.condition,
            InventoryItem.language == item.language, InventoryItem.is_foil == item.is_foil))).scalars().first()
        if twin is not None:
            twin.quantity += item.quantity
            twin.online_quantity += item.online_quantity
            await db.delete(item)
        else:
            item.card_id = card.id
        remapped.append((m.group(0), card.id))
    return remapped, unmatched
