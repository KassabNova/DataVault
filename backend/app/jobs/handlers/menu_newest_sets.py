"""E16: recompute the TCG menu's newest sets daily, after the TCGCSV (21:00 UTC) and Scryfall syncs."""
from app.jobs.runner import ItemSpec, JobHandler, RunContext, register


class MenuNewestSets(JobHandler):
    name = "menu_newest_sets"
    schedule_kind = "daily_utc"
    schedule_value = "23:30"            # 17:30 Mexico City
    max_attempts = 2
    resumable = False

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        return [ItemSpec("menu", {}, "Sets nuevos del menú TCG")]

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict:
        from app.catalog import newest_sets
        async with ctx.session_factory() as db:
            out = await newest_sets.refresh(db)
            await db.commit()
        summary = {g: [s["code"] for s in v] for g, v in out.items()}
        ctx.summary.update(summary)
        return summary


register(MenuNewestSets())
