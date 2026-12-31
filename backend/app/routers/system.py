import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.registry import get_adapter, list_adapters
from app.security.deps import require_owner
from app.database import get_db
from app.models.game import Game

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1")


@router.get("/games")
async def list_games(include_disabled: bool = False, db: AsyncSession = Depends(get_db)):
    """Games shown in the UI. Disabled games are left out unless asked for."""
    q = select(Game).order_by(Game.name)
    if not include_disabled:
        q = q.where(Game.enabled.is_(True))
    result = await db.execute(q)
    games = result.scalars().all()
    return [{"id": g.id, "name": g.name, "enabled": g.enabled} for g in games]


@router.post("/sync/cards", dependencies=[Depends(require_owner)])
async def sync_cards(game_id: str, background_tasks: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    game = await db.get(Game, game_id)
    if game is not None and game.catalog_source == "tcgcsv":
        raise HTTPException(409, f"{game_id} catalog comes from TCGCSV; run POST /api/v1/prices/sync instead")
    if game_id not in list_adapters():
        raise HTTPException(404, f"No adapter for game: {game_id}")
    # mtg is the only adapter left (D13); its daily job is scryfall_sync
    background_tasks.add_task(_run_sync, game_id)
    return {"status": "started", "game_id": game_id}


async def _run_sync(game_id: str):
    logger.info("Starting card sync for %s", game_id)
    adapter = get_adapter(game_id)
    count = await adapter.sync_cards()
    logger.info("Sync complete for %s: %d cards", game_id, count)
