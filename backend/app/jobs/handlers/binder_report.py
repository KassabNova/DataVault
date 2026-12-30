"""Weekly (Mondays, 15:00 UTC = 9:00 in Mexico City): which singles should move into, between or out of binders
after the week's price changes. The report itself is live at /locations/binder-report; this records the counts
so the Dashboard and the jobs panel show them."""
from app.jobs.runner import ItemSpec, JobHandler, SkipRun, RunContext, register
from app.services import locations
from app.store_time import today


class BinderReport(JobHandler):
    name = "binder_report"
    schedule_kind = "daily_utc"
    schedule_value = "15:00"
    max_attempts = 2
    resumable = False

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        if today().weekday() != 0 and ctx.trigger != "manual":
            raise SkipRun("el reporte de carpetas corre los lunes")
        return [ItemSpec("report", {}, "Cartas por mover entre carpetas")]

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict:
        async with ctx.session_factory() as db:
            r = await locations.binder_report(db)
        counts = {k: len(v) for k, v in r.items() if isinstance(v, list)}
        ctx.summary.update(counts)
        return counts


register(BinderReport())
