"""E14 R3.4: online buylist quotes past their validity close by themselves (daily)."""
from app.jobs.runner import ItemSpec, JobHandler, RunContext, register


class BuylistQuoteExpire(JobHandler):
    name = "buylist_quote_expire"
    schedule_kind = "daily_utc"
    schedule_value = "08:00"            # 02:00 Mexico City
    max_attempts = 1
    resumable = False

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        return [ItemSpec("expire", {}, "Cerrar cotizaciones vencidas")]

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict:
        from app.buylist import online
        async with ctx.session_factory() as db:
            n = await online.expire(db)
            await db.commit()
        ctx.summary.update({"expired": n})
        return {"expired": n}


register(BuylistQuoteExpire())
