"""Enabled-game helpers (E4 R1.3): disabled games are hidden from the catalog,
shop, POS search and scanner filters, but their data is kept."""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.game import Game


async def enabled_game_ids(db: AsyncSession) -> set[str]:
    return {g for (g,) in (await db.execute(select(Game.id).where(Game.enabled.is_(True)))).all()}


async def is_enabled(db: AsyncSession, game_id: str) -> bool:
    game = await db.get(Game, game_id)
    return bool(game and game.enabled)
