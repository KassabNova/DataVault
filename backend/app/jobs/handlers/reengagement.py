"""Daily re-engagement emails (E2 task 8). 16:00 UTC = 10:00 in Mexico City."""
from app.jobs.runner import ItemSpec, JobHandler, RunContext, register
from app.loyalty import reengagement


class Reengagement(JobHandler):
    name = "reengagement_emails"
    schedule_kind = "daily_utc"
    schedule_value = "16:00"
    max_attempts = 2
    resumable = False

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        return [ItemSpec("send", {}, "Correos a clientes que no vienen")]

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict:
        async with ctx.session_factory() as db:
            result = await reengagement.run(db)
            await db.commit()
        ctx.summary.update(result)
        return result


register(Reengagement())
