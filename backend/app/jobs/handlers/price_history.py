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
