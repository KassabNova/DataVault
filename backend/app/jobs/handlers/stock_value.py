"""E23: nightly snapshot of the stock value (cost and shelf) per game and category."""
from app.jobs.runner import ItemSpec, JobHandler, RunContext, register


class StockValueDaily(JobHandler):
    name = "stock_value_daily"
    schedule_kind = "daily_utc"
    schedule_value = "07:30"            # 01:30 Mexico City, after the store closes
    max_attempts = 2
    resumable = False

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        return [ItemSpec("snapshot", {}, "Valor del inventario")]

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict:
        from app.services import analytics
        async with ctx.session_factory() as db:
            n = await analytics.snapshot_stock_value(db)
            await db.commit()
        ctx.summary.update({"rows": n})
        return {"rows": n}


register(StockValueDaily())
