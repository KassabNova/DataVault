"""Legacy price sync (Scryfall bulk for MTG, TCGTracking for other games) as a
job with one item per game, every 6 hours. Replaced by E4 task 8/11; games
whose catalog comes from TCGCSV (Riftbound) are skipped because tcgcsv_sync
already prices them."""
from __future__ import annotations

from sqlalchemy import select

from app.adapters.registry import get_adapter, list_adapters
from app.config import settings
from app.jobs.runner import ItemSpec, JobHandler, RunContext, register
from app.models.game import Game


class PriceSyncHandler(JobHandler):
    name = "price_sync"
    schedule_kind = "interval"
    schedule_value = str(settings.sync_schedule_hours * 3600)
    max_attempts = 2
    resumable = False  # a restart just waits for the next interval

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        async with ctx.session_factory() as db:
            tcgcsv_catalog = {g for (g,) in (await db.execute(
                select(Game.id).where(Game.catalog_source == "tcgcsv"))).all()}
            disabled = {g for (g,) in (await db.execute(select(Game.id).where(Game.enabled.is_(False)))).all()}
        return [ItemSpec(key=g, label=g) for g in list_adapters() if g not in tcgcsv_catalog | disabled]

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict:
        count = await get_adapter(item.key).sync_prices()
        return {"records": count}


register(PriceSyncHandler())
