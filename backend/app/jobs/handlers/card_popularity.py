"""E4 task 5c: daily popularity scores. 22:30 UTC, after the TCGCSV (21:00) and Scryfall (09:30) prices."""
from app.jobs.runner import ItemSpec, JobHandler, RunContext, register


class CardPopularityJob(JobHandler):
    name = "card_popularity"
    schedule_kind = "daily_utc"
    schedule_value = "22:30"
    max_attempts = 2
    resumable = False

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        return [ItemSpec("score", {}, "Cartas populares")]

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict:
        from app.catalog import popularity
        async with ctx.session_factory() as db:
            result = await popularity.run(db)
            await db.commit()
        ctx.summary.update(result)
        return result


register(CardPopularityJob())
