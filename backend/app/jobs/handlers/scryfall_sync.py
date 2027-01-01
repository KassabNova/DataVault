"""E4 task 8: daily MTG sync from Scryfall: new cards, TCGplayer ids and Scryfall market prices."""
from app.jobs.runner import ItemSpec, JobHandler, RunContext, SkipRun, register


class ScryfallSync(JobHandler):
    name = "scryfall_sync"
    schedule_kind = "daily_utc"
    schedule_value = "09:30"          # Scryfall refreshes its bulk files overnight (US); ~3:30 in Mexico City
    max_attempts = 2
    resumable = False

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        from app.models.game import Game
        async with ctx.session_factory() as db:
            g = await db.get(Game, "mtg")
        if g is None or not g.enabled or g.catalog_source != "scryfall":
            raise SkipRun("MTG no está activo con catálogo de Scryfall")
        return [ItemSpec("mtg", {}, "Scryfall default_cards")]

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict:
        from app.adapters.mtg import Adapter as MTGAdapter, iter_bulk_cards
        from app.catalog.scryfall_sync import apply_bulk
        from app.catalog.set_icons import sync as sync_icons
        adapter = MTGAdapter()
        path = await adapter._download_bulk_data()
        new = await adapter._import_cards(path, None)            # INSERT OR IGNORE: only new printings are added
        async with ctx.session_factory() as db:
            stats = await apply_bulk(db, iter_bulk_cards(path))
            from app.pricing import history                  # E17
            from app.store_time import today
            from sqlalchemy import text
            day = (await db.execute(text(
                "SELECT MAX(data_date) FROM current_price WHERE source = 'scryfall'"))).scalar() or today().isoformat()
            stats["history"] = await history.update(db, "scryfall", day)
            from app.config import settings
            stats["price_file"] = await history.save_scryfall_day(db, settings.data_dir, day)   # Scryfall keeps no history
            from app.catalog.slugs import fill_all as fill
            stats["slugs_added"] = await fill(db)
            await db.commit()
            try:                                                   # E11: set symbols; a failure here doesn't fail the prices
                stats["set_icons"] = await sync_icons(db)
                await db.commit()
            except Exception as e:  # noqa: BLE001
                await db.rollback()
                stats["set_icons"] = {"error": str(e)[:200]}
        stats["inserted_or_existing"] = new
        ctx.summary.update(stats)
        return {k: v for k, v in stats.items() if k != "missing_ids_by_layout"}


register(ScryfallSync())
