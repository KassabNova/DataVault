"""Daily: remind people signed up for tomorrow's events (E9 task 6). 16:00 UTC = 10:00 in Mexico City."""
from app.jobs.runner import ItemSpec, JobHandler, RunContext, register
from app.services import signups


class EventReminders(JobHandler):
    name = "event_reminders"
    schedule_kind = "daily_utc"
    schedule_value = "16:00"
    max_attempts = 2
    resumable = False

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        return [ItemSpec("send", {}, "Recordatorios de eventos de mañana")]

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict:
        async with ctx.session_factory() as db:
            n = await signups.send_reminders(db)
            await db.commit()
        ctx.summary["sent"] = n
        return {"sent": n}


register(EventReminders())
