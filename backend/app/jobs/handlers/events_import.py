"""E9 task 7: import the store's Wizards events every 6 hours (R5). Play! Pokémon joins with task 8."""
import asyncio

from app.jobs.runner import ItemSpec, JobHandler, RunContext, SkipRun, register


class EventsImport(JobHandler):
    name = "events_import"
    schedule_kind = "interval"
    schedule_value = str(6 * 3600)
    max_attempts = 2
    resumable = False

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        from app.settings_registry import get_setting
        async with ctx.session_factory() as db:
            store = str(await get_setting(db, "wizards_store_id") or "").strip()
        if not store:
            raise SkipRun("sin número de tienda de Wizards (Configuración → Tienda online)")
        return [ItemSpec("wizards", {"store_id": store}, f"Wizards · tienda {store}")]

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict:
        from app.events_import import sync, wizards
        items = await asyncio.to_thread(wizards.fetch, item.payload["store_id"])   # SourceChanged / network → item fails, nothing written
        async with ctx.session_factory() as db:
            stats = await sync.apply(db, "wizards", items)
            await db.commit()
        ctx.summary.update({f"wizards_{k}": v for k, v in stats.items()} | {"wizards_seen": len(items)})
        return stats


register(EventsImport())
