"""E19: every 30 minutes ask Mercado Pago about open payments (missed webhooks) and cancel online orders whose
payment window passed unpaid."""
from app.jobs.runner import ItemSpec, JobHandler, RunContext, register


class MpReconcile(JobHandler):
    name = "mp_reconcile"
    schedule_kind = "interval"
    schedule_value = "1800"
    max_attempts = 2
    resumable = False

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        from app.payments import mercadopago as mp
        return [ItemSpec("reconcile", {}, "Pagos de Mercado Pago")] if mp.configured() else []

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict:
        from app.payments import service
        async with ctx.session_factory() as db:
            out = await service.reconcile(db)
            await db.commit()
        ctx.summary.update(out)
        return out


register(MpReconcile())
