"""Nightly: suggested vs shelf price for everything in stock (after the TCGCSV prices land).
02:00 UTC = 20:00 in Mexico City; the TCGCSV sync starts at 21:00 UTC and spreads over up to 3 h."""
from app.jobs.runner import ItemSpec, JobHandler, RunContext, register
from app.services import price_check


class PriceCheck(JobHandler):
    name = "price_check"
    schedule_kind = "daily_utc"
    schedule_value = "02:00"
    max_attempts = 2
    resumable = False

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        return [ItemSpec("check", {}, "Revisión de precios contra el mercado")]

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict:
        async with ctx.session_factory() as db:
            counts = await price_check.run_nightly(db)
            await db.commit()
        ctx.summary.update(counts)
        return counts


register(PriceCheck())
