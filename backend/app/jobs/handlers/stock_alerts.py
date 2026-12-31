"""E11 R6: stock alerts («Avísame»), every 10 minutes."""
from app.jobs.runner import ItemSpec, JobHandler, RunContext, register


class StockAlerts(JobHandler):
    name = "stock_alerts"
    schedule_kind = "interval"
    schedule_value = str(10 * 60)
    max_attempts = 1
    resumable = False

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        return [ItemSpec("check", {}, "Avisos de existencia")]

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict:
        from app.services import stock_alerts
        async with ctx.session_factory() as db:
            result = await stock_alerts.run(db)
            await db.commit()
        ctx.summary.update(result)
        return result


register(StockAlerts())
