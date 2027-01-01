"""E17: weekly prune of the price history and its sizes."""
from app.jobs.runner import ItemSpec, JobHandler, RunContext, register


class PriceHistoryPrune(JobHandler):
    name = "price_history_prune"
    schedule_kind = "daily_utc"          # runs daily, works on Mondays only
    schedule_value = "11:00"
    max_attempts = 1
    resumable = False

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        return [ItemSpec("prune", {}, "Limpiar historial de precios")]

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict:
        from app.pricing import history
        from app.store_time import today
        async with ctx.session_factory() as db:
            if today().weekday() != 0 and not ctx.params.get("force"):
                out = {"skipped": "solo los lunes", **await history.sizes(db)}
            else:
                out = await history.prune(db, today())
                await db.commit()
        ctx.summary.update(out)
        return out


register(PriceHistoryPrune())


class PriceHistoryBackfill(JobHandler):
    """E17 R2: rebuild the TCGCSV side of the history from the day zips on disk (manual)."""
    name = "price_history_backfill"
    schedule_kind = "manual"
    max_attempts = 1
    resumable = False

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        return [ItemSpec("backfill", {}, "Historial de precios desde el archivo TCGCSV")]

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict:
        from pathlib import Path
        from sqlalchemy import select
        from app.config import settings
        from app.models.game import Game
        from app.pricing import history
        async with ctx.session_factory() as db:
            games = [g for (g,) in (await db.execute(select(Game.id).where(Game.tcgcsv_category_id.is_not(None)))).all()]
            out = await history.backfill_tcgcsv(db, Path(settings.data_dir) / "tcgcsv" / "archive", games)
            out["sizes"] = await history.sizes(db)
            await db.commit()
        summary = {"days": out["days"], "sizes": out["sizes"],
                   "per_day": [{k: d.get(k) for k in ("day", "prices", "points")} for d in out["detail"]]}
        ctx.summary.update(summary)
        return summary


register(PriceHistoryBackfill())
