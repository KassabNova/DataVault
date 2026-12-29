"""Daily: create upcoming instances of every active series (E9 task 2)."""
from sqlalchemy import select

from app.jobs.runner import ItemSpec, JobHandler, RunContext, register
from app.models.event import EventSeries
from app.services import events


class EventSeriesGenerate(JobHandler):
    name = "event_series_generate"
    schedule_kind = "daily_utc"
    schedule_value = "09:00"
    max_attempts = 2
    resumable = False

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        return [ItemSpec("generate", {}, "Eventos recurrentes")]

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict:
        async with ctx.session_factory() as db:
            n = 0
            for s in (await db.execute(select(EventSeries).where(EventSeries.active.is_(True)))).scalars():
                n += await events.generate(db, s)
            await db.commit()
        ctx.summary["created"] = n
        return {"created": n}


register(EventSeriesGenerate())
